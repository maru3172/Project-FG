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
		if (Session->SavedPublicEvents.Num()==Regions.Num()) { PublicEvents=Session->SavedPublicEvents; return; }
		PublicEvents.Reset();
		for (int32 R=0; R<Regions.Num(); ++R)
		{
			FFGPublicEvent Event;
			Event.RegionIndex = R;
			Event.StartTime = GetWorldTime()+25.0f+R*20.0f;
			Event.EndTime = Event.StartTime+EventDuration;
			PublicEvents.Add(Event);
		}
	}
}

void AFGWorldDirector::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (HasAuthority() && GetGameInstance()) { GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>()->SavedPublicEvents=PublicEvents; }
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
	EnsurePhaseContent();RefreshPhaseCollision();
	const float Now=GetWorldTime();
	for (auto& E : PublicEvents)
	{
		if (Now>=E.EndTime)
		{
			++E.Sequence;
			E.ZoneIndex=INDEX_NONE;
			E.StartTime=E.EndTime+FMath::Max(10.0f,EventInterval-EventDuration);
			E.EndTime=E.StartTime+EventDuration;
		}
		if (Now>=E.StartTime && E.ZoneIndex==INDEX_NONE)
		{
			TArray<int32> Candidates;
			for (int32 I=0; I<Zones.Num(); ++I) { if (Zones[I].RegionIndex==E.RegionIndex && !Zones[I].bDedicatedRaidZone) { Candidates.Add(I); } }
			if (!Candidates.IsEmpty()) { E.ZoneIndex=Candidates[E.Sequence%Candidates.Num()]; ForceNetUpdate(); }
		}
	}
}

void AFGWorldDirector::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AFGWorldDirector,Members);
	DOREPLIFETIME(AFGWorldDirector,PublicEvents);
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
