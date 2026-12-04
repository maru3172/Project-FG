// Copyright Epic Games, Inc. All Rights Reserved.


#include "Variant_Shooter/AI/ShooterNPC.h"
#include "ShooterWeapon.h"
#include "Components/SkeletalMeshComponent.h"
#include "Camera/CameraComponent.h"
#include "Kismet/KismetMathLibrary.h"
#include "Engine/World.h"
#include "ShooterGameMode.h"
#include "Components/CapsuleComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "TimerManager.h"
#include "Engine/DamageEvents.h"
#include "Net/UnrealNetwork.h"
#include "GameFramework/Controller.h"
#include "World/FGWorldDirector.h"

float AShooterNPC::GetHealthFraction() const
{
	return FMath::Clamp(CurrentHP/FMath::Max(HealthBarMaxHP,1.0f),0.0f,1.0f);
}
bool AShooterNPC::IsNetRelevantFor(const AActor* RealViewer,const AActor* ViewTarget,const FVector& SrcLocation) const
{
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->IsVisibleTo(this,RealViewer)) { return false; }
	return Super::IsNetRelevantFor(RealViewer,ViewTarget,SrcLocation);
}

float AShooterNPC::GetDamageTrailFraction() const
{
	return FMath::Clamp(DamageTrailHP/FMath::Max(HealthBarMaxHP,1.0f),GetHealthFraction(),1.0f);
}

float AShooterNPC::GetHealthBarOpacity() const
{
	return CurrentHP>0.0f ? 1.0f : FMath::Clamp(HealthBarDeathRemaining/.2f,0.0f,1.0f);
}

FVector AShooterNPC::GetHealthBarLocation() const
{
	const FVector Head=GetMesh()->DoesSocketExist(TEXT("head")) ? GetMesh()->GetSocketLocation(TEXT("head")) : GetActorLocation()+FVector(0,0,GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
	return Head+FVector(0,0,28.0f);
}

void AShooterNPC::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AShooterNPC,CurrentHP);
	DOREPLIFETIME(AShooterNPC,HealthBarMaxHP);
	DOREPLIFETIME(AShooterNPC,bIsZoneBoss);
	DOREPLIFETIME(AShooterNPC,BossName);
	DOREPLIFETIME(AShooterNPC,WorldZoneIndex);DOREPLIFETIME(AShooterNPC,WorldPhaseIndex);
}

void AShooterNPC::OnRep_CurrentHP()
{
	ObserveHealthChange();
}

void AShooterNPC::ObserveHealthChange()
{
	if (!bHealthPresentationReady || CurrentHP==PresentedHP) { return; }
	if (CurrentHP<PresentedHP)
	{
		// Preserve the visible tail on repeated hits; it must never jump upward.
		const bool AlreadyFollowing=DamageTrailHP>PresentedHP+KINDA_SMALL_NUMBER;
		RecentHealthLoss=PresentedHP-CurrentHP;
		if (!AlreadyFollowing)
		{
			DamageTrailHP=PresentedHP;
			DamageTrailDelay=.12f;DamageTrailVelocity=0.0f;
		}
		if (CurrentHP<=0.0f) { HealthBarDeathRemaining=.95f; }
	}
	else
	{
		// Healing/reset is immediate, without showing a false damage segment.
		DamageTrailHP=CurrentHP;
		DamageTrailVelocity=0.0f;
		DamageTrailDelay=0.0f;
		HealthBarDeathRemaining=0.0f;
	}
	PresentedHP=CurrentHP;
}

void AShooterNPC::UpdateHealthPresentation(float DeltaSeconds)
{
	ObserveHealthChange();
	float Remaining=FMath::Max(DeltaSeconds,0.0f);
	const float Hold=FMath::Min(DamageTrailDelay,Remaining);
	DamageTrailDelay-=Hold;
	Remaining-=Hold;
	// A moving target with critical damping keeps draining during automatic
	// fire. Repeated hits must not restart a longer-than-refire hold/tween.
	while (Remaining>SMALL_NUMBER)
	{
		const float Step=FMath::Min(Remaining,1.0f/240.0f),Before=DamageTrailHP;
		DamageTrailVelocity+=((CurrentHP-DamageTrailHP)*400.0f-40.0f*DamageTrailVelocity)*Step;
		DamageTrailHP=FMath::Clamp(DamageTrailHP+DamageTrailVelocity*Step,CurrentHP,Before);
		Remaining-=Step;
	}
	if (DamageTrailHP-CurrentHP<.01f) { DamageTrailHP=CurrentHP;DamageTrailVelocity=0; }
	// Ease both into and out of the pale same-hue tint, including repeated hits.
	const float TintGoal=FMath::Clamp((DamageTrailHP-CurrentHP)/FMath::Max(1.0f,RecentHealthLoss),0.0f,1.0f);
	DamageTrailTint=FMath::Lerp(DamageTrailTint,TintGoal,1.0f-FMath::Exp(-FMath::Max(DeltaSeconds,0.0f)/.06f));
	HealthBarDeathRemaining=FMath::Max(0.0f,HealthBarDeathRemaining-DeltaSeconds);
}

void AShooterNPC::BeginPlay()
{
	Super::BeginPlay();
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld()))
	{
		if (HasAuthority() && D->Regions.IsValidIndex(D->ActiveRegionIndex) && WorldZoneIndex==INDEX_NONE) { WorldZoneIndex=D->FindZoneAtLocation(GetActorLocation());if (WorldZoneIndex==INDEX_NONE) { WorldZoneIndex=-2; } }
		D->RegisterPhaseActor(this);
	}
	RestMeshTransform = GetMesh()->GetRelativeTransform();
	if (HasAuthority()) { HealthBarMaxHP=FMath::Max(CurrentHP,1.0f); }
	PresentedHP=DamageTrailHP=CurrentHP;
	bHealthPresentationReady=true;

	// spawn the weapon
	FActorSpawnParameters SpawnParams;
	SpawnParams.Owner = this;
	SpawnParams.Instigator = this;
	SpawnParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;

	if (HasAuthority() && WeaponClass) { Weapon = GetWorld()->SpawnActor<AShooterWeapon>(WeaponClass, GetActorTransform(), SpawnParams); }
}

void AShooterNPC::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	UpdateHealthPresentation(DeltaSeconds);
	if (bIsDead) { return; }
	FlinchAmount *= FMath::Exp(-25.0f*DeltaSeconds);
	GetMesh()->SetRelativeLocation(RestMeshTransform.GetLocation()+FlinchOffset*FlinchAmount);
	GetMesh()->SetRelativeRotation(RestMeshTransform.Rotator()+FRotator(2.5f*FlinchAmount,0,0));
}

void AShooterNPC::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->UnregisterPhaseActor(this); }
	Super::EndPlay(EndPlayReason);

	// clear the death timer
	GetWorld()->GetTimerManager().ClearTimer(DeathTimer);
}

float AShooterNPC::TakeDamage(float Damage, struct FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->CanInteract(DamageCauser ? DamageCauser : EventInstigator ? EventInstigator->GetPawn() : nullptr,this)) { return 0; }
	if (!HasAuthority() || GetNetMode()==NM_Client) { return 0.0f; }
	// Nearby patrols and bosses share a team. Their crossfire must not clear
	// an encounter before the player fights it; player damage remains unchanged.
	const AShooterNPC* Attacker=EventInstigator ? Cast<AShooterNPC>(EventInstigator->GetPawn()) : nullptr;
	if (!Attacker && DamageCauser) { Attacker=Cast<AShooterNPC>(DamageCauser->GetInstigator()); }
	if (Attacker && Attacker->TeamByte==TeamByte) { return 0.0f; }
	// ignore if already dead
	if (bIsDead)
	{
		return 0.0f;
	}

	// Reduce HP
	const float Applied = FMath::Clamp(Damage,0.0f,CurrentHP);
	CurrentHP -= Applied;
	ObserveHealthChange();
	if (Applied>0.0f) { ForceNetUpdate(); }
	if (Applied > 0.0f && CurrentHP > 0.0f)
	{
		FVector Direction = GetActorForwardVector();
		if (DamageEvent.IsOfType(FPointDamageEvent::ClassID)) { Direction = static_cast<const FPointDamageEvent&>(DamageEvent).ShotDirection; }
		FlinchOffset = GetActorTransform().InverseTransformVectorNoScale(Direction*2.8f);
		FlinchAmount = 1.0f;
	}

	// Have we depleted HP?
	if (CurrentHP <= 0.0f)
	{
		Die();
	}

	return Applied;
}

void AShooterNPC::AttachWeaponMeshes(AShooterWeapon* WeaponToAttach)
{
	const FAttachmentTransformRules AttachmentRule(EAttachmentRule::SnapToTarget, false);

	// attach the weapon actor
	WeaponToAttach->AttachToActor(this, AttachmentRule);

	// attach the weapon meshes
	WeaponToAttach->GetFirstPersonMesh()->AttachToComponent(GetFirstPersonMesh(), AttachmentRule, FirstPersonWeaponSocket);
	WeaponToAttach->GetThirdPersonMesh()->AttachToComponent(GetMesh(), AttachmentRule, ThirdPersonWeaponSocket);
}

void AShooterNPC::PlayFiringMontage(UAnimMontage* Montage)
{
	// unused
}

void AShooterNPC::AddWeaponRecoil(float Recoil)
{
	// unused
}

void AShooterNPC::UpdateWeaponHUD(int32 CurrentAmmo, int32 MagazineSize)
{
	// unused
}

FVector AShooterNPC::GetWeaponTargetLocation()
{
	// start aiming from the camera location
	const FVector AimSource = GetMesh()->DoesSocketExist(TEXT("head")) ? GetMesh()->GetSocketLocation(TEXT("head")) : GetActorLocation()+FVector(0,0,64);

	FVector AimDir, AimTarget = FVector::ZeroVector;

	// do we have an aim target?
	if (CurrentAimTarget)
	{
		// target the actor location
		AimTarget = CurrentAimTarget->GetActorLocation();

		// apply a vertical offset to target head/feet
		AimTarget.Z += FMath::RandRange(MinAimOffsetZ, MaxAimOffsetZ);

		// get the aim direction and apply randomness in a cone
		AimDir = (AimTarget - AimSource).GetSafeNormal();
		AimDir = UKismetMathLibrary::RandomUnitVectorInConeInDegrees(AimDir, AimVarianceHalfAngle);

		
	} else {

		// no aim target, so just use the camera facing
		AimDir = UKismetMathLibrary::RandomUnitVectorInConeInDegrees(GetFirstPersonCameraComponent()->GetForwardVector(), AimVarianceHalfAngle);

	}

	// calculate the unobstructed aim target location
	AimTarget = AimSource + (AimDir * AimRange);

	// run a visibility trace to see if there's obstructions
	FHitResult OutHit;

	FCollisionQueryParams QueryParams;
	QueryParams.AddIgnoredActor(this);
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->IgnoreOtherPhases(QueryParams,this); }

	GetWorld()->LineTraceSingleByChannel(OutHit, AimSource, AimTarget, ECC_Visibility, QueryParams);

	// return either the impact point or the trace end
	return OutHit.bBlockingHit ? OutHit.ImpactPoint : OutHit.TraceEnd;
}

void AShooterNPC::AddWeaponClass(const TSubclassOf<AShooterWeapon>& InWeaponClass)
{
	// unused
}

void AShooterNPC::OnWeaponActivated(AShooterWeapon* InWeapon)
{
	// unused
}

void AShooterNPC::OnWeaponDeactivated(AShooterWeapon* InWeapon)
{
	// unused
}

void AShooterNPC::OnSemiWeaponRefire()
{
	// are we still shooting?
	if (bIsShooting)
	{
		// fire the weapon
		if (Weapon) { Weapon->StartFiring(); }
	}
}

void AShooterNPC::Die()
{
	// ignore if already dead
	if (bIsDead)
	{
		return;
	}

	// raise the dead flag
	bIsDead = true;
	GetMesh()->SetRelativeTransform(RestMeshTransform);
	bIsShooting = false;
	if (IsValid(Weapon)) { Weapon->DeactivateWeapon(); }

	// grant the death tag to the character
	Tags.Add(DeathTag);

	// call the delegate
	OnPawnDeath.Broadcast();

	// increment the team score
	if (AShooterGameMode* GM = Cast<AShooterGameMode>(GetWorld()->GetAuthGameMode()))
	{
		GM->IncrementTeamScore(TeamByte);
	}

	// disable capsule collision
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	// stop movement
	GetCharacterMovement()->StopMovementImmediately();
	GetCharacterMovement()->StopActiveMovement();

	// enable ragdoll physics on the third person mesh
	GetMesh()->SetCollisionProfileName(RagdollCollisionProfile);
	GetMesh()->SetSimulatePhysics(true);
	GetMesh()->SetPhysicsBlendWeight(1.0f);

	// schedule actor destruction
	GetWorld()->GetTimerManager().SetTimer(DeathTimer, this, &AShooterNPC::DeferredDestruction, DeferredDestructionTime, false);
}

void AShooterNPC::DeferredDestruction()
{
	Destroy();
}

void AShooterNPC::StartShooting(AActor* ActorToShoot)
{
	// save the aim target
	CurrentAimTarget = ActorToShoot;

	// raise the flag
	bIsShooting = true;

	// signal the weapon
	if (Weapon) { Weapon->StartFiring(); }
}

void AShooterNPC::StopShooting()
{
	// lower the flag
	bIsShooting = false;

	// signal the weapon
	if (Weapon) { Weapon->StopFiring(); }
}
