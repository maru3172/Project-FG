#include "World/FGPatrolCamp.h"
#include "World/FGPatrolController.h"
#include "World/FGWorldDirector.h"
#include "ShooterNPC.h"
#include "ShooterCharacter.h"
#include "Components/BoxComponent.h"
#include "Components/BrushComponent.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/PlayerController.h"
#include "NavigationSystem.h"
#include "Engine/World.h"
#include "Kismet/GameplayStatics.h"
#include "UObject/ConstructorHelpers.h"

AFGPatrolCamp::AFGPatrolCamp()
{
	PrimaryActorTick.bCanEverTick=true;
	PrimaryActorTick.TickInterval=.5f;
	bNetLoadOnClient=false;
	PatrolBounds=CreateDefaultSubobject<UBoxComponent>(TEXT("Patrol navigation bounds"));
	PatrolBounds->SetupAttachment(GetBrushComponent());
	PatrolBounds->SetBoxExtent(FVector(7000,7000,5000));
	PatrolBounds->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	PatrolBounds->SetCanEverAffectNavigation(false);
	PatrolBounds->SetHiddenInGame(true);
	PatrolBounds->Mobility=EComponentMobility::Static;
	static ConstructorHelpers::FClassFinder<AShooterNPC> Enemy(TEXT("/Game/Variant_Shooter/Blueprints/AI/BP_ShooterNPC"));
	NPCClass=Enemy.Class;
}

bool AFGPatrolCamp::IsArrivalSafe(const APawn* Player)
{
	if (!Player) { return true; }
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(Player->GetWorld()))
	{
		for (const auto& Zone:D->Zones)
		{
			if (!Zone.bDedicatedRaidZone && Zone.RegionIndex==D->ActiveRegionIndex && FVector::DistSquared2D(Player->GetActorLocation(),Zone.SpawnLocation)<FMath::Square(4500.0f)) { return true; }
		}
	}
	return false;
}

void AFGPatrolCamp::BuildPatrolNavigation()
{
	if (UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld()))
	{
		Nav->OnNavigationBoundsUpdated(this);
		Nav->Build();
	}
}

bool AFGPatrolCamp::HasPatrolNavigation() const
{
	if (const UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld()))
	{
		FNavLocation Point;
		return Nav->ProjectPointToNavigation(GetActorLocation(),Point,FVector(600,600,2500));
	}
	return false;
}

void AFGPatrolCamp::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority() || GetNetMode()==NM_Client) { return; }
	const float Now=GetWorld()->GetTimeSeconds();
	ActiveNPCs.RemoveAll([](const AShooterNPC* NPC){return !IsValid(NPC) || NPC->CurrentHP<=0;});
	if (bHadLivingGroup && ActiveNPCs.IsEmpty())
	{
		NextSpawnTime=Now+RespawnSeconds;
		bHadLivingGroup=false;
	}
	float Nearest=MAX_flt;
	for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It)
	{
		if (const AShooterCharacter* Player=Cast<AShooterCharacter>((*It)->GetPawn()); Player && !Player->IsDead())
		{
			if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && (D->GetPlayerZone(It->Get())!=ZoneIndex || D->GetPlayerPhase(It->Get())!=PhaseIndex)) { continue; }
			Nearest=FMath::Min(Nearest,FVector::Dist2D(GetActorLocation(),Player->GetActorLocation()));
		}
	}
	if (Nearest>DespawnRadius && !ActiveNPCs.IsEmpty())
	{
		RetireGroup();
		NextSpawnTime=FMath::Max(NextSpawnTime,Now+10);
	}
	else if (ActiveNPCs.IsEmpty() && Nearest<ActivationRadius && Nearest>3500 && Now>=NextSpawnTime) { SpawnGroup(); }
}

void AFGPatrolCamp::SpawnGroup()
{
	UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());
	if (!Nav || !NPCClass) { return; }
	const int32 Count=bBossEncounter ? 1 : FMath::Clamp(GroupSize,1,6);
	for (int32 I=0;I<Count;++I)
	{
		const float Angle=I*2*PI/FMath::Max(GroupSize,1);
		const FVector Desired=GetActorLocation()+FVector(FMath::Cos(Angle)*420,FMath::Sin(Angle)*420,0);
		FNavLocation Ground;
		if (!Nav->ProjectPointToNavigation(Desired,Ground,FVector(600,600,2500))) { continue; }
		const FVector Position=Ground.Location+FVector(0,0,100);
		// All landing pads remain clear even when a group projects onto nearby navmesh.
		bool bSafe=true;
		if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld()))
		{
			for (const auto& Zone:D->Zones)
			{
				if (!Zone.bDedicatedRaidZone && Zone.RegionIndex==D->ActiveRegionIndex && FVector::DistSquared2D(Position,Zone.SpawnLocation)<FMath::Square(5500.0f)) { bSafe=false; break; }
			}
		}
		if (!bSafe) { continue; }
		const float Scale=bBossEncounter ? 1.2f : 1.0f;
		const FTransform Transform(FRotator(0,GetActorRotation().Yaw+I*35,0),Position+FVector(0,0,(Scale-1)*100),FVector(Scale));
		AShooterNPC* NPC=GetWorld()->SpawnActorDeferred<AShooterNPC>(NPCClass,Transform,this,nullptr,ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButDontSpawnIfColliding);
		if (!NPC) { continue; }
		NPC->AIControllerClass=AFGPatrolController::StaticClass();
		NPC->AutoPossessAI=EAutoPossessAI::Disabled;
		NPC->SetReplicates(true);
		NPC->SetReplicateMovement(true);
		NPC->WorldZoneIndex=ZoneIndex;NPC->WorldPhaseIndex=PhaseIndex;
		NPC->Tags.AddUnique(TEXT("Enemy"));
		NPC->Tags.AddUnique(TEXT("RegionalPatrol"));
		if (bBossEncounter)
		{
			NPC->bIsZoneBoss=true;
			NPC->BossName=BossName;
			NPC->CurrentHP=BossHealth;
			NPC->Tags.AddUnique(TEXT("ZoneBoss"));
		}
		UGameplayStatics::FinishSpawningActor(NPC,Transform);
		NPC->SpawnDefaultController();
		ActiveNPCs.Add(NPC);
	}
	if (!ActiveNPCs.IsEmpty()) { bHadLivingGroup=true; ++SpawnGeneration; }
	else { NextSpawnTime=GetWorld()->GetTimeSeconds()+2; }
}

void AFGPatrolCamp::RetireGroup()
{
	for (AShooterNPC* NPC:ActiveNPCs)
	{
		if (!IsValid(NPC)) { continue; }
		NPC->StopShooting();
		if (AController* Controller=NPC->GetController()) { Controller->UnPossess(); Controller->Destroy(); }
		NPC->Destroy();
	}
	ActiveNPCs.Reset();
	bHadLivingGroup=false;
}
void AFGPatrolCamp::InitializePhaseCopy(int32 Phase)
{
	PhaseIndex=Phase;ActiveNPCs.Reset();SpawnGeneration=0;NextSpawnTime=0;bHadLivingGroup=false;
}

void AFGPatrolCamp::EndPlay(const EEndPlayReason::Type Reason)
{
	if (HasAuthority()) { RetireGroup(); }
	Super::EndPlay(Reason);
}
