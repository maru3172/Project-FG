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
	if (Zones[ZoneIndex].bDedicatedRaidZone) { return false; }
	const int32 DestinationRegion=Zones[ZoneIndex].RegionIndex;
	if (DestinationRegion!=ActiveRegionIndex)
	{
		// A region is a different UWorld, never a neighboring island in this world.
		// Remote players need an actual region-server endpoint before this branch
		// can be used in multiplayer; never server-travel everyone as a side effect.
		if (GetNetMode()!=NM_Standalone || !Regions.IsValidIndex(DestinationRegion) || Regions[DestinationRegion].LevelName.IsNone()) { return false; }
		GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>()->PendingZoneIndex=ZoneIndex;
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
	if (!HasAuthority()) { return; }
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
