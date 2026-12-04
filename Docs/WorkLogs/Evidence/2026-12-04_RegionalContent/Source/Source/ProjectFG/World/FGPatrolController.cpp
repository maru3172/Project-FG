#include "World/FGPatrolController.h"
#include "World/FGPatrolCamp.h"
#include "World/FGFieldRaidSite.h"
#include "World/FGWorldDirector.h"
#include "ShooterNPC.h"
#include "ShooterCharacter.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "NavigationSystem.h"
#include "Navigation/PathFollowingComponent.h"
#include "Engine/World.h"

AFGPatrolController::AFGPatrolController()
{
	PrimaryActorTick.bCanEverTick=true;
	PrimaryActorTick.TickInterval=.15f;
}

void AFGPatrolController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);
	HomeLocation=InPawn->GetActorLocation();
	if (AShooterNPC* NPC=Cast<AShooterNPC>(InPawn))
	{
		NPC->OnPawnDeath.AddDynamic(this,&AFGPatrolController::OnNPCDied);
		NPC->GetCharacterMovement()->MaxWalkSpeed=NPC->bIsZoneBoss ? 300 : 220;
		NPC->GetCharacterMovement()->bOrientRotationToMovement=false;
		LastHP=NPC->CurrentHP;
	}
	NextDecisionTime=GetWorld()->GetTimeSeconds()+FMath::FRandRange(.2f,1.5f);
}

bool AFGPatrolController::CanEngage(const APawn* Player,float Range) const
{
	const AShooterCharacter* Shooter=Cast<AShooterCharacter>(Player);
	if (!Shooter || Shooter->IsDead() || AFGPatrolCamp::IsArrivalSafe(Shooter) || !GetPawn()) { return false; }
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (D && !D->CanInteract(GetPawn(),Player)) { return false; }
	if (AFGFieldRaidSite::IsInActiveRaid(Shooter)) { return false; }
	if (FVector::DistSquared2D(GetPawn()->GetActorLocation(),Player->GetActorLocation())>FMath::Square(Range)) { return false; }
	const AShooterNPC* OwnerNPC=Cast<AShooterNPC>(GetPawn());
	const float HomeRange=OwnerNPC && OwnerNPC->bIsZoneBoss ? 6000.0f : 9000.0f;
	if (FVector::DistSquared2D(HomeLocation,Player->GetActorLocation())>FMath::Square(HomeRange)) { return false; }
	FCollisionQueryParams Params(SCENE_QUERY_STAT(PatrolSight),false,GetPawn());
	if (D) { D->IgnoreOtherPhases(Params,GetPawn()); }
	FHitResult Hit;
	GetWorld()->LineTraceSingleByChannel(Hit,GetPawn()->GetPawnViewLocation(),Player->GetPawnViewLocation(),ECC_Visibility,Params);
	return !Hit.bBlockingHit || Hit.GetActor()==Player;
}

void AFGPatrolController::StopBurst()
{
	if (AShooterNPC* NPC=Cast<AShooterNPC>(GetPawn())) { NPC->StopShooting(); }
	bBurstActive=false;
}

void AFGPatrolController::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	AShooterNPC* NPC=Cast<AShooterNPC>(GetPawn());
	if (!HasAuthority() || !NPC || NPC->CurrentHP<=0) { return; }
	const float Now=GetWorld()->GetTimeSeconds();
	if (NPC->CurrentHP<LastHP) { AlertUntil=Now+8; }
	LastHP=NPC->CurrentHP;
	const float Range=Now<AlertUntil ? 8000 : NPC->bIsZoneBoss ? 6000 : 4500;
	if (!IsValid(CombatTarget) || !CanEngage(CombatTarget,Range+1000))
	{
		CombatTarget=nullptr;
		StopBurst();
		float Nearest=Range;
		for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It)
		{
			APawn* Player=(*It)->GetPawn();
			if (CanEngage(Player,Nearest))
			{
				CombatTarget=Player;
				Nearest=FVector::Dist2D(NPC->GetActorLocation(),Player->GetActorLocation());
			}
		}
		if (CombatTarget) { NextBurstTime=Now+(NPC->bIsZoneBoss ? 1.0f : .75f); NextDecisionTime=0; }
	}
	if (CombatTarget)
	{
		SetFocus(CombatTarget);
		if (bBurstActive && Now>=BurstEndTime) { StopBurst(); NextBurstTime=Now+(NPC->bIsZoneBoss ? FMath::FRandRange(1.3f,2.0f) : FMath::FRandRange(1.6f,2.5f)); }
		if (!bBurstActive && Now>=NextBurstTime) { NPC->StartShooting(CombatTarget); bBurstActive=true; BurstEndTime=Now+(NPC->bIsZoneBoss ? .42f : .26f); }
		if (Now>=NextDecisionTime)
		{
			const float Distance=FVector::Dist2D(NPC->GetActorLocation(),CombatTarget->GetActorLocation());
			if (Distance>2100)
			{
				const FVector Destination=CombatTarget->GetActorLocation();
				if (FVector::DistSquared2D(Destination,HomeLocation)<FMath::Square(4500.0f)) { MoveToLocation(Destination,1500); }
			}
			else { StopMovement(); }
			NextDecisionTime=Now+1;
		}
	}
	else if (Now>=NextDecisionTime)
	{
		ClearFocus(EAIFocusPriority::Gameplay);
		FNavLocation Point;
		if (UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld()); Nav && Nav->GetRandomReachablePointInRadius(HomeLocation,1100,Point)) { MoveToLocation(Point.Location,100); SetFocalPoint(Point.Location); }
		NextDecisionTime=Now+FMath::FRandRange(4.0f,7.0f);
	}
}

void AFGPatrolController::OnNPCDied()
{
	StopBurst(); StopMovement(); UnPossess(); Destroy();
}

void AFGPatrolController::OnUnPossess()
{
	if (AShooterNPC* NPC=Cast<AShooterNPC>(GetPawn())) { NPC->StopShooting(); NPC->OnPawnDeath.RemoveAll(this); }
	CombatTarget=nullptr;
	Super::OnUnPossess();
}
