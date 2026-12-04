#include "World/FGWorldDirector.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerState.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/Character.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Net/UnrealNetwork.h"
#include "World/FGWorldTravelSubsystem.h"
#include "Kismet/GameplayStatics.h"
#include "Engine/GameInstance.h"
#include "TimerManager.h"
#include "ShooterCharacter.h"
#include "ShooterNPC.h"
#include "ShooterProjectile.h"
#include "World/FGPatrolCamp.h"
#include "World/FGFieldRaidSite.h"
#include "Components/PrimitiveComponent.h"
#include "Components/CapsuleComponent.h"
#include "World/FGLocalSessionSubsystem.h"
#include "ShooterPlayerController.h"
#include "World/FGRegionalActivity.h"
#include "NavigationSystem.h"

namespace
{
	bool ContainsPoint(const TArray<FVector2D>& Polygon,FVector2D Point)
	{
		bool Inside=false;
		for (int32 I=0,J=Polygon.Num()-1; I<Polygon.Num(); J=I++)
		{
			const auto& A=Polygon[I]; const auto& B=Polygon[J];
			if ((A.Y>Point.Y)!=(B.Y>Point.Y) && Point.X<(B.X-A.X)*(Point.Y-A.Y)/(B.Y-A.Y)+A.X) { Inside=!Inside; }
		}
		return Inside;
	}
}

AFGWorldDirector::AFGWorldDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.25f;
	bReplicates = true;
	bAlwaysRelevant = true;
	SetReplicateMovement(false);
}

AFGWorldDirector* AFGWorldDirector::Find(const UWorld* World)
{
	if (World) { for (TActorIterator<AFGWorldDirector> It(World); It; ++It) { return *It; } }
	return nullptr;
}

void AFGWorldDirector::BeginPlay()
{
	Super::BeginPlay();
	if (!HasAuthority()) { SetActorTickInterval(0); }
	MaxPlayersPerPhase = FMath::Clamp(MaxPlayersPerPhase,1,20);
	if (HasAuthority())
	{
		UFGWorldTravelSubsystem* Session=GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>();
		WorldTimeOffset=Session->GetSessionTime()-GetWorld()->GetTimeSeconds();
		auto Initialize=[this](TArray<FFGPublicEvent>& Output,const TArray<FFGPublicEvent>& Saved,float Delay,float Duration,bool bPublic)
		{
			if (Saved.Num()==Regions.Num()) { Output=Saved;return; }Output.Reset();
			for (int32 R=0;R<Regions.Num();++R)
			{
				FFGPublicEvent Event;Event.RegionIndex=R;Event.ZoneIndex=GetRotationZone(R,0);
				Event.StartTime=GetWorldTime()+Delay+R*8;Event.EndTime=Event.StartTime+Duration;
				Event.bActivitySelected=!bPublic;Event.ActivityKind=bPublic ? EFGActivityKind::Signal : static_cast<EFGActivityKind>(R);Output.Add(Event);
			}
		};
		Initialize(PublicEvents,Session->SavedPublicEvents,25,EventDuration,true);
		Initialize(RegionalActivities,Session->SavedRegionalActivities,8,RegionalActivityDuration,false);
	}
}

void AFGWorldDirector::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (HasAuthority() && GetGameInstance())
	{
		UFGWorldTravelSubsystem* Session=GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>();Session->SavedPublicEvents=PublicEvents;Session->SavedRegionalActivities=RegionalActivities;
	}
	Super::EndPlay(EndPlayReason);
}

int32 AFGWorldDirector::FindZoneAtLocation(FVector Location) const
{
	for (int32 I=0; I<Zones.Num(); ++I)
	{
		const auto& Z = Zones[I];
		if (ActiveRegionIndex==INDEX_NONE || Z.RegionIndex!=ActiveRegionIndex) { continue; }
		// Half-open bounds give a shared boundary exactly one owner.
		if (Location.X>=Z.Minimum.X && Location.X<=Z.Maximum.X && Location.Y>=Z.Minimum.Y && Location.Y<=Z.Maximum.Y && (Z.Boundary.Num()<3 || ContainsPoint(Z.Boundary,FVector2D(Location))) && !ContainsPoint(Z.ExcludedBoundary,FVector2D(Location))) { return I; }
	}
	return INDEX_NONE;
}

int32 AFGWorldDirector::GetPlayerZone(APlayerController* Player) const
{
	if (!Player) { return INDEX_NONE; }
	for (const auto& M : Members) { if (M.Player == Player->PlayerState) { return M.ZoneIndex; } }
	return Player->GetPawn() ? FindZoneAtLocation(Player->GetPawn()->GetActorLocation()) : INDEX_NONE;
}

int32 AFGWorldDirector::GetPlayerPhase(APlayerController* Player) const
{
	if (Player) { for (const auto& M : Members) { if (M.Player == Player->PlayerState) { return M.PhaseIndex; } } }
	return 0;
}

int32 AFGWorldDirector::GetPhasePopulation(int32 ZoneIndex, int32 PhaseIndex) const
{
	int32 Count=0;
	for (const auto& M : Members) { if (IsValid(M.Player) && M.ZoneIndex==ZoneIndex && M.PhaseIndex==PhaseIndex) { ++Count; } }
	return Count;
}

int32 AFGWorldDirector::AllocatePhase(int32 ZoneIndex) const
{
	for (int32 I=0; I<=Members.Num(); ++I) { if (GetPhasePopulation(ZoneIndex,I)<MaxPlayersPerPhase) { return I; } }
	return 0;
}

void AFGWorldDirector::Assign(APlayerController* Player, int32 ZoneIndex)
{
	if (!HasAuthority() || !Player || !Player->PlayerState) { return; }
	FFGPhaseMember* Member=Members.FindByPredicate([Player](const FFGPhaseMember& M){return M.Player==Player->PlayerState;});
	if (Member && Member->ZoneIndex==ZoneIndex) { return; }
	const int32 Phase=Zones.IsValidIndex(ZoneIndex) ? AllocatePhase(ZoneIndex) : 0;
	if (!Member) { Member=&Members.AddDefaulted_GetRef(); Member->Player=Player->PlayerState; }
	Member->ZoneIndex=ZoneIndex;
	Member->PhaseIndex=Phase;
	bPhaseCollisionDirty=true;
	ForceNetUpdate();
}

void AFGWorldDirector::RefreshMembership()
{
	if (!HasAuthority()) { return; }
	TSet<APlayerState*> Active;
	for (auto It=GetWorld()->GetPlayerControllerIterator(); It; ++It)
	{
		APlayerController* PC=It->Get();
		if (PC && PC->PlayerState) { Active.Add(PC->PlayerState); }
	}
	Members.RemoveAll([&Active](const FFGPhaseMember& M){return !IsValid(M.Player) || !Active.Contains(M.Player);});
	for (auto It=GetWorld()->GetPlayerControllerIterator(); It; ++It)
	{
		APlayerController* PC=It->Get();
		if (PC && PC->GetPawn()) { Assign(PC,FindZoneAtLocation(PC->GetPawn()->GetActorLocation())); }
	}
	if (GetGameInstance()->GetSubsystem<UFGLocalSessionSubsystem>()->IsEnabled())
	{
		for (auto& M:Members)
		{
			for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It)
			{
				if (auto* PC=Cast<AShooterPlayerController>(It->Get());PC && PC->PlayerState==M.Player)
				{
					M.SessionPlayerId=PC->SessionPlayerId;M.PartyId=PC->SessionPartyId;M.PartyLeader=nullptr;
					for (const auto& Other:Members) { if (Other.SessionPlayerId==PC->SessionPartyLeaderId) { M.PartyLeader=Other.Player;break; } }
				}
			}
		}
	}
	ReconcileParties();
}

bool AFGWorldDirector::InviteToParty(APlayerController* Inviter,APlayerState* Target)
{
	if (!HasAuthority() || !Inviter || !Target || Target==Inviter->PlayerState) { return false; }
	auto* From=Members.FindByPredicate([Inviter](const auto& M){return M.Player==Inviter->PlayerState;});
	const auto* To=Members.FindByPredicate([Target](const auto& M){return M.Player==Target;});
	if (!From || !To || To->PartyLeader || (From->PartyLeader && From->PartyLeader!=From->Player)) { return false; }
	PartyInvitations.Add(Target,From->Player);return true;
}

bool AFGWorldDirector::RespondToPartyInvite(APlayerController* Player,bool bAccept)
{
	if (!HasAuthority() || !Player) { return false; }
	const auto* Invitation=PartyInvitations.Find(Player->PlayerState);if (!Invitation) { return false; }
	APlayerState* Sender=Invitation->Get();PartyInvitations.Remove(Player->PlayerState);
	if (!bAccept) { return true; }
	auto* From=Members.FindByPredicate([Sender](const auto& M){return M.Player==Sender;});
	auto* To=Members.FindByPredicate([Player](const auto& M){return M.Player==Player->PlayerState;});
	if (!From || !To || To->PartyLeader || (From->PartyLeader && From->PartyLeader!=Sender)) { return false; }
	int32 Count=From->PartyLeader ? 1 : 2;for (const auto& M:Members) { if (M.PartyLeader==Sender) { ++Count; } }
	// A party must fit inside a single phase; never silently split it on join.
	if (Count>MaxPlayersPerPhase) { return false; }
	From->PartyLeader=Sender;To->PartyLeader=Sender;ReconcileParties();ForceNetUpdate();return true;
}

void AFGWorldDirector::LeaveParty(APlayerController* Player)
{
	if (!HasAuthority() || !Player) { return; }
	auto* M=Members.FindByPredicate([Player](const auto& E){return E.Player==Player->PlayerState;});
	if (!M) { return; }M->PartyLeader=nullptr;ReconcileParties();ForceNetUpdate();
}

void AFGWorldDirector::ReconcileParties()
{
	if (GetGameInstance()->GetSubsystem<UFGLocalSessionSubsystem>()->IsEnabled())
	{
		TSet<FGuid> Parties;for (const auto& M:Members) { if (M.PartyId.IsValid()) { Parties.Add(M.PartyId); } }
		for (const FGuid& Party:Parties)
		{
			TSet<int32> PartyZones;for (const auto& M:Members) { if (M.PartyId==Party && Zones.IsValidIndex(M.ZoneIndex)) { PartyZones.Add(M.ZoneIndex); } }
			for (int32 Zone:PartyZones)
			{
				TArray<FFGPhaseMember*> Group;for (auto& M:Members) { if (M.PartyId==Party && M.ZoneIndex==Zone) { Group.Add(&M); } }
				int32 Phase=Group[0]->PhaseIndex;
				auto Fits=[&](int32 Candidate) { int32 Others=0;for (const auto& M:Members) { if (M.ZoneIndex==Zone && M.PhaseIndex==Candidate && M.PartyId!=Party) { ++Others; } }return Others+Group.Num()<=MaxPlayersPerPhase; };
				if (!Fits(Phase)) { for (Phase=0;Phase<=Members.Num() && !Fits(Phase);++Phase) {} }
				for (auto* M:Group) { if (M->PhaseIndex!=Phase) { M->PhaseIndex=Phase;bPhaseCollisionDirty=true;ForceNetUpdate(); } }
			}
		}return;
	}
	for (auto It=PartyInvitations.CreateIterator();It;++It)
	{
		if (!It.Key().IsValid() || !It.Value().IsValid() || !Members.ContainsByPredicate([&](const auto& M){return M.Player==It.Value().Get();})) { It.RemoveCurrent(); }
	}
	TSet<APlayerState*> Leaders;for (const auto& M:Members) { if (M.PartyLeader) { Leaders.Add(M.PartyLeader); } }
	bool Changed=false;
	for (APlayerState* Leader:Leaders)
	{
		TArray<FFGPhaseMember*> Party;for (auto& M:Members) { if (M.PartyLeader==Leader) { Party.Add(&M); } }
		if (Party.Num()<2) { for (auto* M:Party) { M->PartyLeader=nullptr;Changed=true; }continue; }
		if (!Party.ContainsByPredicate([Leader](const auto* M){return M->Player==Leader;}))
		{
			Leader=Party[0]->Player;for (auto* M:Party) { M->PartyLeader=Leader; }Changed=true;
		}
		TSet<int32> PartyZones;for (const auto* M:Party) { if (Zones.IsValidIndex(M->ZoneIndex)) { PartyZones.Add(M->ZoneIndex); } }
		for (int32 Zone:PartyZones)
		{
			TArray<FFGPhaseMember*> Group;for (auto* M:Party) { if (M->ZoneIndex==Zone) { Group.Add(M); } }
			int32 Phase=Group[0]->PhaseIndex;
			auto Fits=[&](int32 Candidate)
			{
				int32 Others=0;for (const auto& M:Members) { if (M.ZoneIndex==Zone && M.PhaseIndex==Candidate && M.PartyLeader!=Leader) { ++Others; } }
				return Others+Group.Num()<=MaxPlayersPerPhase;
			};
			if (!Fits(Phase)) { for (Phase=0;Phase<=Members.Num() && !Fits(Phase);++Phase) {} }
			for (auto* M:Group) { if (M->PhaseIndex!=Phase) { M->PhaseIndex=Phase;Changed=true; } }
		}
	}
	if (Changed) { bPhaseCollisionDirty=true;ForceNetUpdate(); }
}

bool AFGWorldDirector::AreZonesAdjacent(int32 A, int32 B) const
{
	return Zones.IsValidIndex(A) && Zones.IsValidIndex(B) && Zones[A].Neighbors.Contains(B) && Zones[B].Neighbors.Contains(A);
}

float AFGWorldDirector::GetWorldTime() const
{
	const AGameStateBase* GS=GetWorld()->GetGameState();
	return (GS ? GS->GetServerWorldTimeSeconds() : GetWorld()->GetTimeSeconds())+WorldTimeOffset;
}

bool AFGWorldDirector::IsEventActive(int32 ZoneIndex) const
{
	const float Now=GetWorldTime();
	for (const auto& E : PublicEvents) { if (E.ZoneIndex==ZoneIndex && Now>=E.StartTime && Now<E.EndTime) { return true; } }
	return false;
}
bool AFGWorldDirector::IsRegionalActivityActive(int32 ZoneIndex) const
{
	const float Now=GetWorldTime();
	for (const auto& E:RegionalActivities) { if (E.ZoneIndex==ZoneIndex && Now>=E.StartTime && Now<E.EndTime) { return true; } }return false;
}
int32 AFGWorldDirector::GetRotationZone(int32 RegionIndex,int32 Sequence) const
{
	TArray<int32> Candidates;
	for (int32 I=0;I<Zones.Num();++I) { if (Zones[I].RegionIndex==RegionIndex && !Zones[I].bDedicatedRaidZone) { Candidates.Add(I); } }
	return Candidates.IsEmpty() ? INDEX_NONE : Candidates[FMath::Max(0,Sequence)%Candidates.Num()];
}

bool AFGWorldDirector::TravelToSpawn(APlayerController* Player, int32 ZoneIndex)
{
	if (!HasAuthority() || !Player || !Player->GetPawn() || !Zones.IsValidIndex(ZoneIndex)) { return false; }
	if (const AShooterCharacter* Character=Cast<AShooterCharacter>(Player->GetPawn());Character && Character->IsDead()) { return false; }
	if (Zones[ZoneIndex].bDedicatedRaidZone) { return false; }
	const int32 DestinationRegion=Zones[ZoneIndex].RegionIndex;
	if (DestinationRegion!=ActiveRegionIndex)
	{
		if (!Regions.IsValidIndex(DestinationRegion) || Regions[DestinationRegion].LevelName.IsNone()) { return false; }
		if (GetNetMode()!=NM_Standalone)
		{
			// A listen host owns the server world and cannot leave it independently.
			if (Player->IsLocalController()) { return false; }
			const FString Endpoint=GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>()->GetLocalRegionServer(DestinationRegion);
			if (Endpoint.IsEmpty()) { return false; }
			return GetGameInstance()->GetSubsystem<UFGLocalSessionSubsystem>()->BeginTravel(Cast<AShooterPlayerController>(Player),DestinationRegion,ZoneIndex,Endpoint);
		}
		GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>()->PendingZoneIndex=ZoneIndex;
		if (const auto* Pawn=Cast<AShooterCharacter>(Player->GetPawn()))
		{
			FFGRegionTravelState State;if (Pawn->CaptureRegionState(State)) { GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>()->PendingState=State; }
		}
		const FName Level=Regions[DestinationRegion].LevelName;
		GetWorldTimerManager().SetTimerForNextTick(FTimerDelegate::CreateWeakLambda(this,[this,Level](){UGameplayStatics::OpenLevel(this,Level);}));
		return true;
	}
	APawn* Pawn=Player->GetPawn();
	if (!Pawn->TeleportTo(Zones[ZoneIndex].SpawnLocation,Pawn->GetActorRotation(),false,false)) { return false; }
	if (ACharacter* Character=Cast<ACharacter>(Pawn)) { Character->GetCharacterMovement()->StopMovementImmediately(); }
	Assign(Player,ZoneIndex);
	return true;
}

void AFGWorldDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	UpdatePhasePresentation();
	if (!HasAuthority()) { RefreshPhaseCollision();return; }
	// Visible cliff collisions are the primary boundary. Recover rare bypasses
	// without closing the legitimate links between neighboring patrol zones.
	if (Regions.IsValidIndex(ActiveRegionIndex) && Regions[ActiveRegionIndex].Boundary.Num()>=3)
	{
		for (auto It=LastSafeLocations.CreateIterator();It;++It) { if (!It.Key().IsValid()) { It.RemoveCurrent(); } }
		const auto& Boundary=Regions[ActiveRegionIndex].Boundary;
		for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It)
		{
			APawn* Pawn=(*It)->GetPawn();if (!Pawn) { continue; }
			ACharacter* Character=Cast<ACharacter>(Pawn);
			if (ContainsPoint(Boundary,FVector2D(Pawn->GetActorLocation())))
			{
				if (!Character || Character->GetCharacterMovement()->IsMovingOnGround()) { LastSafeLocations.Add(Pawn,Pawn->GetActorLocation()); }
			}
			else
			{
				const FVector* Safe=LastSafeLocations.Find(Pawn);
				const auto* Arrival=Zones.FindByPredicate([this](const auto& Z){return Z.RegionIndex==ActiveRegionIndex && !Z.bDedicatedRaidZone;});
				if (Safe || Arrival)
				{
					Pawn->SetActorLocation(Safe ? *Safe : Arrival->SpawnLocation,false,nullptr,ETeleportType::TeleportPhysics);
					if (Character) { Character->GetCharacterMovement()->StopMovementImmediately(); }
				}
			}
		}
	}
	RefreshMembership();
	EnsurePhaseContent();EnsureRegionalActivities();RefreshPhaseCollision();
	const float Now=GetWorldTime();
	auto Advance=[this,Now](TArray<FFGPublicEvent>& Schedule,float Interval,float Duration,bool bPublic)
	{
		const float Step=FMath::Max(Duration+10,Interval);
		for (auto& E:Schedule)
		{
			if (Now>=E.EndTime)
			{
				const int32 Skipped=FMath::FloorToInt((Now-E.EndTime)/Step)+1;
				E.Sequence+=Skipped;E.StartTime+=Step*Skipped;E.EndTime=E.StartTime+Duration;
				E.ZoneIndex=GetRotationZone(E.RegionIndex,E.Sequence);E.bActivitySelected=!bPublic;
				if (!bPublic) { E.ActivityKind=static_cast<EFGActivityKind>(E.RegionIndex); }ForceNetUpdate();
			}
			if (E.ZoneIndex==INDEX_NONE) { E.ZoneIndex=GetRotationZone(E.RegionIndex,E.Sequence); }
			if (bPublic && Now>=E.StartTime && Now<E.EndTime && !E.bActivitySelected)
			{
				E.ActivityKind=PublicActivityPool.IsEmpty() ? EFGActivityKind::Signal : PublicActivityPool[FMath::RandHelper(PublicActivityPool.Num())];
				E.bActivitySelected=true;ForceNetUpdate();
			}
		}
	};
	Advance(PublicEvents,EventInterval,EventDuration,true);
	Advance(RegionalActivities,RegionalActivityInterval,RegionalActivityDuration,false);
}

void AFGWorldDirector::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AFGWorldDirector,Members);
	DOREPLIFETIME(AFGWorldDirector,PublicEvents);
	DOREPLIFETIME(AFGWorldDirector,RegionalActivities);
	DOREPLIFETIME(AFGWorldDirector,WorldTimeOffset);
}

bool AFGWorldDirector::ResolvePhase(const AActor* Actor,int32& Zone,int32& Phase) const
{
	Zone=INDEX_NONE;Phase=0;
	for (int32 Depth=0;IsValid(Actor) && Depth<8;++Depth,Actor=Actor->GetOwner())
	{
		const APlayerState* State=nullptr;
		if (const APlayerController* PC=Cast<APlayerController>(Actor)) { State=PC->PlayerState; }
		else if (const AShooterCharacter* Player=Cast<AShooterCharacter>(Actor)) { State=Player->GetPlayerState(); }
		if (Actor->IsA<APlayerController>() || Actor->IsA<AShooterCharacter>())
		{
			if (const auto* Member=Members.FindByPredicate([State](const auto& M){return State && M.Player==State;})) { Zone=Member->ZoneIndex;Phase=Member->PhaseIndex; }
			return true;
		}
		if (const AShooterNPC* NPC=Cast<AShooterNPC>(Actor);NPC && NPC->WorldZoneIndex!=INDEX_NONE) { Zone=NPC->WorldZoneIndex;Phase=NPC->WorldPhaseIndex;return true; }
		if (const AFGFieldRaidSite* Site=Cast<AFGFieldRaidSite>(Actor)) { Zone=Site->ZoneIndex;Phase=Site->PhaseIndex;return true; }
		if (const AFGRegionalActivity* Site=Cast<AFGRegionalActivity>(Actor)) { Zone=Site->ZoneIndex;Phase=Site->PhaseIndex;return true; }
		if (const AShooterProjectile* Shot=Cast<AShooterProjectile>(Actor);Shot && Shot->bUsesWorldPhase) { Zone=Shot->WorldZoneIndex;Phase=Shot->WorldPhaseIndex;return true; }
	}
	return false;
}
bool AFGWorldDirector::CanInteract(const AActor* Source,const AActor* Target) const
{
	if (!Regions.IsValidIndex(ActiveRegionIndex)) { return true; }
	int32 A,B,PA,PB;const bool BoundA=ResolvePhase(Source,A,PA),BoundB=ResolvePhase(Target,B,PB);
	if ((BoundA && !Zones.IsValidIndex(A)) || (BoundB && !Zones.IsValidIndex(B))) { return false; }
	return !BoundA || !BoundB || (A==B && PA==PB);
}
bool AFGWorldDirector::IsVisibleTo(const AActor* Subject,const AActor* Viewer) const
{
	if (const APlayerController* PC=Cast<APlayerController>(Viewer);PC && Subject==PC->GetPawn()) { return true; }
	return Subject==Viewer || CanInteract(Subject,Viewer);
}
void AFGWorldDirector::RegisterPhaseActor(AActor* Actor)
{
	if (!IsValid(Actor) || PhaseActors.Contains(Actor)) { return; }
	PhaseActors.Add(Actor);bPhaseCollisionDirty=true;
	auto Moving=[](AActor* A)->UPrimitiveComponent* { if (ACharacter* P=Cast<ACharacter>(A)) { return P->GetCapsuleComponent(); }if (AShooterProjectile* Shot=Cast<AShooterProjectile>(A)) { return Shot->GetPhaseCollision(); }return nullptr; };
	for (AActor* Other:PhaseActors)
	{
		if (!IsValid(Other) || Other==Actor || CanInteract(Actor,Other)) { continue; }
		if (UPrimitiveComponent* C=Moving(Actor)) { C->IgnoreActorWhenMoving(Other,true);PhaseIgnoredActors.FindOrAdd(C).Add(Other); }
		if (UPrimitiveComponent* C=Moving(Other)) { C->IgnoreActorWhenMoving(Actor,true);PhaseIgnoredActors.FindOrAdd(C).Add(Actor); }
	}
}
void AFGWorldDirector::UnregisterPhaseActor(AActor* Actor)
{
	PhaseActors.Remove(Actor);bPhaseCollisionDirty=true;
	for (auto& Pair:PhaseHiddenActors) { if (APlayerController* PC=Pair.Key.Get()) { if (Pair.Value.Remove(Actor)) { PC->HiddenActors.Remove(Actor); } } }
}
void AFGWorldDirector::IgnoreOtherPhases(FCollisionQueryParams& Params,const AActor* Source) const
{
	for (const auto& Actor:PhaseActors) { if (IsValid(Actor) && !CanInteract(Source,Actor)) { Params.AddIgnoredActor(Actor); } }
}
void AFGWorldDirector::UpdatePhasePresentation()
{
	for (auto It=PhaseActors.CreateIterator();It;++It) { if (!IsValid(*It)) { It.RemoveCurrent();bPhaseCollisionDirty=true; } }
	for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It)
	{
		APlayerController* PC=It->Get();if (!PC || !PC->IsLocalController()) { continue; }
		auto& Hidden=PhaseHiddenActors.FindOrAdd(PC);
		for (AActor* Actor:PhaseActors)
		{
			if (!IsValid(Actor)) { continue; }
			if (!IsVisibleTo(Actor,PC))
			{
				if (!PC->HiddenActors.Contains(Actor)) { PC->HiddenActors.Add(Actor);Hidden.Add(Actor); }
			}
			else if (Hidden.Remove(Actor)) { PC->HiddenActors.Remove(Actor); }
		}
	}
}
void AFGWorldDirector::RefreshPhaseCollision()
{
	// Membership can arrive after an actor on clients. Only rebuild pairwise
	// filters when a membership/actor identity has changed.
	if (!bPhaseCollisionDirty) { return; }bPhaseCollisionDirty=false;
	for (const auto& Pair:PhaseIgnoredActors)
	{
		if (UPrimitiveComponent* Component=Pair.Key.Get())
		{
			for (const auto& Actor:Pair.Value) { if (Actor.IsValid() && Actor.Get()!=Component->GetOwner()->GetInstigator()) { Component->IgnoreActorWhenMoving(Actor.Get(),false); } }
		}
	}
	PhaseIgnoredActors.Reset();
	for (AActor* Actor:PhaseActors)
	{
		if (!IsValid(Actor)) { continue; }UPrimitiveComponent* Component=nullptr;
		if (ACharacter* Pawn=Cast<ACharacter>(Actor)) { Component=Pawn->GetCapsuleComponent(); }
		else if (AShooterProjectile* Shot=Cast<AShooterProjectile>(Actor)) { Component=Shot->GetPhaseCollision(); }
		if (!Component) { continue; }
		for (AActor* Other:PhaseActors)
		{
			if (IsValid(Other) && Other!=Actor && !CanInteract(Actor,Other)) { Component->IgnoreActorWhenMoving(Other,true);PhaseIgnoredActors.FindOrAdd(Component).Add(Other); }
		}
	}
}
void AFGWorldDirector::OnRep_Members() { bPhaseCollisionDirty=true;UpdatePhasePresentation(); }
void AFGWorldDirector::EnsureRegionalActivities()
{
	if (!HasAuthority() || !bRegionalActivitiesEnabled || !Regions.IsValidIndex(ActiveRegionIndex)) { return; }
	if (GetWorld()->GetTimeSeconds()<NextActivitySearchTime) { return; }
	NextActivitySearchTime=GetWorld()->GetTimeSeconds()+1;
	const UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	if (!Nav || !Nav->GetDefaultNavDataInstance()) { return; }
	for (int32 Zone=0;Zone<Zones.Num();++Zone)
	{
		if (Zones[Zone].RegionIndex!=ActiveRegionIndex || Zones[Zone].bDedicatedRaidZone) { continue; }
		TSet<int32> Phases;Phases.Add(0);for (const auto& M:Members) { if (M.ZoneIndex==Zone) { Phases.Add(M.PhaseIndex); } }
		for (int32 Mode=0;Mode<2;++Mode)
		{
			const int32 AnchorKey=Zone*2+Mode;FVector* Anchor=ActivityAnchors.Find(AnchorKey);
			if (!Anchor)
			{
				for (int32 Attempt=0;Attempt<192;++Attempt)
				{
					const float Angle=Attempt*2.39996323f;
					const float Radius=Mode==1 && Attempt==0 ? 0 : 6500.0f+(Attempt/16)*2000;
					FNavLocation Ground;
					if (!Nav->ProjectPointToNavigation(Zones[Zone].EventLocation+FVector(FMath::Cos(Angle),FMath::Sin(Angle),0)*Radius,Ground,FVector(600,600,4000)) || FindZoneAtLocation(Ground.Location)!=Zone) { continue; }
					bool Safe=true;
					// Recast can project onto a narrow cliff lip or bridge edge.
					// A terminal needs a real standing pad, including its E-use radius.
					FCollisionQueryParams Params(SCENE_QUERY_STAT(ActivityPad),false,this);FHitResult Floor;
					const FCollisionObjectQueryParams StaticGround(ECC_WorldStatic);
					if (!GetWorld()->LineTraceSingleByObjectType(Floor,Ground.Location+FVector(0,0,200),Ground.Location-FVector(0,0,350),StaticGround,Params) || Floor.ImpactNormal.Z<.82f) { continue; }
					Ground.Location=Floor.ImpactPoint;
					const FCollisionShape Standing=FCollisionShape::MakeCapsule(40,96);
					if (GetWorld()->OverlapBlockingTestByChannel(Ground.Location+FVector(0,0,100),FQuat::Identity,ECC_Pawn,Standing,Params)) { continue; }
					const FVector Offsets[]={FVector(300,0,0),FVector(-300,0,0),FVector(0,300,0),FVector(0,-300,0)};
					for (const FVector& Offset:Offsets)
					{
						const FVector Point=Ground.Location+Offset;FHitResult Edge;
						if (!GetWorld()->LineTraceSingleByObjectType(Edge,Point+FVector(0,0,250),Point-FVector(0,0,250),StaticGround,Params) || Edge.ImpactNormal.Z<.82f || FMath::Abs(Edge.ImpactPoint.Z-Ground.Location.Z)>85) { Safe=false;break; }
						if (GetWorld()->OverlapBlockingTestByChannel(Edge.ImpactPoint+FVector(0,0,100),FQuat::Identity,ECC_Pawn,Standing,Params)) { Safe=false;break; }
					}
					for (const auto& Z:Zones) { if (!Z.bDedicatedRaidZone && Z.RegionIndex==ActiveRegionIndex && FVector::DistSquared2D(Ground.Location,Z.SpawnLocation)<FMath::Square(8500.0f)) { Safe=false;break; } }
					for (const auto& Road:Roads) { for (int32 I=1;I<Road.Points.Num() && Safe;++I) { if (FVector2D::Distance(FVector2D(Ground.Location),FVector2D(FMath::ClosestPointOnSegment(Ground.Location,Road.Points[I-1],Road.Points[I])))<2500) { Safe=false; } } }
					if (const FVector* Other=ActivityAnchors.Find(Zone*2+(1-Mode));Other && FVector::DistSquared2D(*Other,Ground.Location)<FMath::Square(6000.0f)) { Safe=false; }
					if (Safe) { ActivityAnchors.Add(AnchorKey,Ground.Location+FVector(0,0,65));break; }
				}
				Anchor=ActivityAnchors.Find(AnchorKey);
			}
			if (!Anchor) { continue; }
			for (int32 Phase:Phases)
			{
				const uint64 Key=(uint64(uint32(Zone))<<32)|(uint64(uint32(Phase))<<1)|uint32(Mode);
				if (CreatedActivities.Contains(Key)) { continue; }
				const FTransform Transform(FRotator::ZeroRotator,*Anchor);
				AFGRegionalActivity* Site=GetWorld()->SpawnActorDeferred<AFGRegionalActivity>(AFGRegionalActivity::StaticClass(),Transform,this,nullptr,ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
				if (!Site) { continue; }Site->ZoneIndex=Zone;Site->PhaseIndex=Phase;Site->bPublic=Mode==1;Site->Kind=static_cast<EFGActivityKind>(ActiveRegionIndex);
				UGameplayStatics::FinishSpawningActor(Site,Transform);CreatedActivities.Add(Key);
			}
		}
	}
}
void AFGWorldDirector::EnsurePhaseContent()
{
	if (!HasAuthority()) { return; }
	TSet<uint64> Needed;
	for (const auto& Member:Members)
	{
		if (Member.PhaseIndex>0 && Zones.IsValidIndex(Member.ZoneIndex)) { Needed.Add((uint64(uint32(Member.ZoneIndex))<<32)|uint32(Member.PhaseIndex)); }
	}
	for (uint64 Key:Needed)
	{
		if (CreatedPhaseContent.Contains(Key)) { continue; }CreatedPhaseContent.Add(Key);
		const int32 Zone=int32(Key>>32),Phase=int32(Key&0xffffffff);TArray<AActor*> Templates;
		for (TActorIterator<AFGPatrolCamp> It(GetWorld());It;++It) { if (It->ZoneIndex==Zone && It->PhaseIndex==0) { Templates.Add(*It); } }
		for (TActorIterator<AFGFieldRaidSite> It(GetWorld());It;++It) { if (It->ZoneIndex==Zone && It->PhaseIndex==0) { Templates.Add(*It); } }
		for (AActor* Base:Templates)
		{
			FActorSpawnParameters Params;Params.Template=Base;Params.bDeferConstruction=true;Params.SpawnCollisionHandlingOverride=ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			// A live template already carries its world transform in its root.
			// Override it rather than composing that transform a second time.
			Params.TransformScaleMethod=ESpawnActorScaleMethod::OverrideRootScale;
			AActor* Copy=GetWorld()->SpawnActor<AActor>(Base->GetClass(),Base->GetActorTransform(),Params);if (!Copy) { continue; }
			if (AFGPatrolCamp* Camp=Cast<AFGPatrolCamp>(Copy)) { Camp->InitializePhaseCopy(Phase); }
			if (AFGFieldRaidSite* Site=Cast<AFGFieldRaidSite>(Copy)) { Site->InitializePhaseCopy(Phase); }
			Copy->FinishSpawning(Base->GetActorTransform(),true,nullptr,ESpawnActorScaleMethod::OverrideRootScale);
		}
	}
}
