// Copyright Epic Games, Inc. All Rights Reserved.


#include "ShooterProjectile.h"
#include "Components/SphereComponent.h"
#include "GameFramework/ProjectileMovementComponent.h"
#include "GameFramework/Character.h"
#include "Kismet/GameplayStatics.h"
#include "GameFramework/DamageType.h"
#include "GameFramework/Pawn.h"
#include "GameFramework/Controller.h"
#include "Engine/OverlapResult.h"
#include "Engine/World.h"
#include "TimerManager.h"
#include "ShooterCharacter.h"
#include "ShooterNPC.h"
#include "ShooterTrainingTarget.h"
#include "ShooterImpactEffect.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/DecalComponent.h"
#include "ShooterWeapon.h"
#include "World/FGWorldDirector.h"
#include "Net/UnrealNetwork.h"
#include "World/FGRegionalActivity.h"

AShooterProjectile::AShooterProjectile()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates=true;bNetUseOwnerRelevancy=true;SetReplicateMovement(true);SetNetUpdateFrequency(30);

	// create the collision component and assign it as the root
	RootComponent = CollisionComponent = CreateDefaultSubobject<USphereComponent>(TEXT("Collision Component"));

	CollisionComponent->SetSphereRadius(16.0f);
	CollisionComponent->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	CollisionComponent->SetCollisionResponseToAllChannels(ECR_Block);
	CollisionComponent->CanCharacterStepUpOn = ECanBeCharacterBase::ECB_No;

	// create the projectile movement component. No need to attach it because it's not a Scene Component
	ProjectileMovement = CreateDefaultSubobject<UProjectileMovementComponent>(TEXT("Projectile Movement"));

	ProjectileMovement->InitialSpeed = 3000.0f;
	ProjectileMovement->MaxSpeed = 3000.0f;
	ProjectileMovement->bShouldBounce = true;

	// set the default damage type
	HitDamageType = UDamageType::StaticClass();
}

void AShooterProjectile::BeginPlay()
{
	Super::BeginPlay();
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld()))
	{
		if (HasAuthority() && D->Regions.IsValidIndex(D->ActiveRegionIndex)) { bUsesWorldPhase=true;D->ResolvePhase(GetInstigator(),WorldZoneIndex,WorldPhaseIndex); }
		D->RegisterPhaseActor(this);
	}
	
	// ignore the pawn that shot this projectile
	CollisionComponent->IgnoreActorWhenMoving(GetInstigator(), true);
	if (!bExplodeOnHit)
	{
		// The original foam projectile was too slow and wide for a crisp rifle.
		CollisionComponent->SetSphereRadius(2.5f);
		ProjectileMovement->InitialSpeed = ProjectileMovement->MaxSpeed = 24000.0f;
		ProjectileMovement->Velocity = GetActorForwardVector() * ProjectileMovement->InitialSpeed;
		ProjectileMovement->bForceSubStepping = true;
		ProjectileMovement->bShouldBounce = false;
	}
	SetLifeSpan(8.0f);
	if (!HasAuthority()) { CollisionComponent->SetCollisionEnabled(ECollisionEnabled::NoCollision); }
}

void AShooterProjectile::EndPlay(EEndPlayReason::Type EndPlayReason)
{
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->UnregisterPhaseActor(this); }
	Super::EndPlay(EndPlayReason);

	// clear the destruction timer
	GetWorld()->GetTimerManager().ClearTimer(DestructionTimer);
}

void AShooterProjectile::NotifyHit(class UPrimitiveComponent* MyComp, AActor* Other, class UPrimitiveComponent* OtherComp, bool bSelfMoved, FVector HitLocation, FVector HitNormal, FVector NormalImpulse, const FHitResult& Hit)
{
	if (!HasAuthority()) { return; }
	// ignore if we've already hit something else
	if (bHit)
	{
		return;
	}

	bHit = true;

	// disable collision on the projectile
	CollisionComponent->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	// make AI perception noise
	MakeNoise(NoiseLoudness, GetInstigator(), GetActorLocation(), NoiseRange, NoiseTag);

	FHitResult ResolvedHit = Hit;
	if (bExplodeOnHit)
	{
		
		// apply explosion damage centered on the projectile
		ExplosionCheck(GetActorLocation());

	} else {

		// single hit projectile. Process the collided actor
		const FVector Direction = GetActorForwardVector();
		ResolvedHit = RefineCharacterHit(Other,Hit,Direction);
		ProcessHit(Other,ResolvedHit.GetComponent() ? ResolvedHit.GetComponent() : OtherComp,ResolvedHit.ImpactPoint,Direction,&ResolvedHit);

	}

	// pass control to BP for any extra effects
	BP_OnProjectileHit(ResolvedHit);
	if (!bExplodeOnHit)
	{
		// The projectile is transient; the surface mark is what remains.
		SetActorHiddenInGame(true);
		ProjectileMovement->StopMovementImmediately();
		SetLifeSpan(0.02f);
		return;
	}

	// check if we should schedule deferred destruction of the projectile
	if (DeferredDestructionTime > 0.0f)
	{
		GetWorld()->GetTimerManager().SetTimer(DestructionTimer, this, &AShooterProjectile::OnDeferredDestruction, DeferredDestructionTime, false);

	} else {

		// destroy the projectile right away
		Destroy();
	}
}

void AShooterProjectile::ExplosionCheck(const FVector& ExplosionCenter)
{
	// do a sphere overlap check look for nearby actors to damage
	TArray<FOverlapResult> Overlaps;

	FCollisionShape OverlapShape;
	OverlapShape.SetSphere(ExplosionRadius);

	FCollisionObjectQueryParams ObjectParams;
	ObjectParams.AddObjectTypesToQuery(ECC_Pawn);
	ObjectParams.AddObjectTypesToQuery(ECC_WorldDynamic);
	ObjectParams.AddObjectTypesToQuery(ECC_PhysicsBody);

	FCollisionQueryParams QueryParams;
	QueryParams.AddIgnoredActor(this);
	if (!bDamageOwner)
	{
		QueryParams.AddIgnoredActor(GetInstigator());
	}

	GetWorld()->OverlapMultiByObjectType(Overlaps, ExplosionCenter, FQuat::Identity, ObjectParams, OverlapShape, QueryParams);

	TArray<AActor*> DamagedActors;

	// process the overlap results
	for (const FOverlapResult& CurrentOverlap : Overlaps)
	{
		// overlaps may return the same actor multiple times per each component overlapped
		// ensure we only damage each actor once by adding it to a damaged list
		if (DamagedActors.Find(CurrentOverlap.GetActor()) == INDEX_NONE)
		{
			DamagedActors.Add(CurrentOverlap.GetActor());

			// apply physics force away from the explosion
			const FVector& ExplosionDir = CurrentOverlap.GetActor()->GetActorLocation() - GetActorLocation();

			// push and/or damage the overlapped actor
			ProcessHit(CurrentOverlap.GetActor(), CurrentOverlap.GetComponent(), GetActorLocation(), ExplosionDir.GetSafeNormal());
		}
			
	}
}

FHitResult AShooterProjectile::RefineCharacterHit(AActor* HitActor, const FHitResult& Hit, const FVector& Direction) const
{
	const ACharacter* Character = Cast<ACharacter>(HitActor);
	if (!Character || !Character->GetMesh()) { return Hit; }
	USkeletalMeshComponent* CharacterMesh = Character->GetMesh();
	const FVector Start = Hit.ImpactPoint-Direction*45.0f;
	const FVector End = Hit.ImpactPoint+Direction*150.0f;
	FHitResult BoneHit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(ProjectileBoneRefinement),false);
	// Character capsules do not identify bones. Resolve against the physics
	// asset before deciding head/body, retaining the capsule as the fallback.
	if (CharacterMesh->LineTraceComponent(BoneHit,Start,End,Params)) { return BoneHit; }
	if (CharacterMesh->GetBoneIndex(TEXT("head")) != INDEX_NONE)
	{
		const FVector Center = CharacterMesh->GetSocketLocation(TEXT("head"))+CharacterMesh->GetUpVector()*7.0f;
		const float Along = FMath::Clamp(FVector::DotProduct(Center-Start,Direction),0.0f,(End-Start).Size());
		const FVector Closest = Start+Direction*Along;
		if (FVector::DistSquared(Closest,Center) <= FMath::Square(12.0f))
		{
			BoneHit = Hit;
			BoneHit.BoneName = TEXT("head");
			BoneHit.Component = CharacterMesh;
			BoneHit.ImpactPoint = Closest;
			return BoneHit;
		}
	}
	return Hit;
}

void AShooterProjectile::ProcessHit(AActor* HitActor, UPrimitiveComponent* HitComp, const FVector& HitLocation, const FVector& HitDirection, const FHitResult* PointHit)
{
	if (!HasAuthority() || !IsValid(HitActor) || !IsValid(HitComp)) { return; }
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->CanInteract(this,HitActor)) { return; }
	bool bHeadshot = false;
	bool bConfirmed = false;
	// Only confirmed damage earns the hit/kill cue; a wall hit never does.
	const bool bCombatTarget = HitActor->IsA<ACharacter>() || HitActor->IsA<AShooterTrainingTarget>() || HitActor->IsA<AFGActivityObjective>();
	if (bCombatTarget && HitActor->CanBeDamaged() && (HitActor != GetInstigator() || bDamageOwner))
	{
		APawn* InstigatorPawn = GetInstigator();
		if (PointHit && !bExplodeOnHit)
		{
			if (const AShooterTrainingTarget* Target = Cast<AShooterTrainingTarget>(HitActor)) { bHeadshot = Target->IsHeadComponent(HitComp); }
			else if (const ACharacter* Character = Cast<ACharacter>(HitActor))
			{
				bHeadshot = PointHit->BoneName == TEXT("head") || (Character->GetMesh() && Character->GetMesh()->BoneIsChildOf(PointHit->BoneName,TEXT("head")));
			}
		}
		const float Damage = HitDamage*(bHeadshot ? HeadshotMultiplier : 1.0f);
		const float Applied = PointHit ? UGameplayStatics::ApplyPointDamage(HitActor,Damage,HitDirection,*PointHit,InstigatorPawn ? InstigatorPawn->GetController() : nullptr,this,HitDamageType)
			: UGameplayStatics::ApplyDamage(HitActor,Damage,InstigatorPawn ? InstigatorPawn->GetController() : nullptr,this,HitDamageType);
		bConfirmed = Applied > 0.0f;
		if (Applied > 0.0f)
		{
			const AShooterNPC* NPC = Cast<AShooterNPC>(HitActor);
			const AShooterCharacter* Victim = Cast<AShooterCharacter>(HitActor);
			const AShooterTrainingTarget* Target = Cast<AShooterTrainingTarget>(HitActor);
			const bool bKilled = (NPC && NPC->CurrentHP <= 0.0f) || (Victim && Victim->IsDead()) || (Target && Target->IsDown());
			if (AShooterCharacter* Shooter = Cast<AShooterCharacter>(InstigatorPawn))
			{
				Shooter->ConfirmWeaponHit(Applied,bKilled,HitLocation,bHeadshot);
			}
			if (bKilled && NPC && NPC->GetMesh()->IsSimulatingPhysics())
			{
				NPC->GetMesh()->AddImpulseAtLocation(HitDirection*(bHeadshot ? 2800.0f : 1800.0f),HitLocation,PointHit ? PointHit->BoneName : NAME_None);
			}
		}
	}
	if (PointHit && Cast<AShooterWeapon>(GetOwner()))
	{
		CastChecked<AShooterWeapon>(GetOwner())->BroadcastImpact(HitComp,HitLocation,PointHit->ImpactNormal,bHeadshot,bConfirmed,BulletImpactMaterial);
	}
	else if (PointHit && GetNetMode() != NM_DedicatedServer)
	{
		if (!HitActor->IsA<ACharacter>() && BulletImpactMaterial && HitComp->bReceivesDecals)
		{
			FRotator Rotation = (-PointHit->ImpactNormal).Rotation();
			Rotation.Roll = FMath::FRandRange(-180.0f,180.0f);
			if (UDecalComponent* Mark = UGameplayStatics::SpawnDecalAttached(BulletImpactMaterial,FVector(2.0f,3.5f,3.5f),HitComp,NAME_None,HitLocation+PointHit->ImpactNormal*0.25f,Rotation,EAttachLocation::KeepWorldPosition,20.0f))
			{
				Mark->SetFadeScreenSize(0.001f);
				Mark->SetFadeOut(17.5f,2.5f,false);
			}
		}
		if (AShooterImpactEffect* Effect = GetWorld()->SpawnActor<AShooterImpactEffect>(HitLocation+PointHit->ImpactNormal,FRotator::ZeroRotator))
		{
			Effect->InitializeImpact(PointHit->ImpactNormal,bHeadshot && bConfirmed,bConfirmed);
		}
	}

	// have we hit a physics object?
	if (HitComp->IsSimulatingPhysics())
	{
		// give some physics impulse to the object
		HitComp->AddImpulseAtLocation(HitDirection * PhysicsForce, HitLocation);
	}
}

void AShooterProjectile::OnDeferredDestruction()
{
	// destroy this actor
	Destroy();
}

void AShooterProjectile::SetNoiseTag(const FName& Tag)
{
	NoiseTag = Tag;
}
void AShooterProjectile::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);DOREPLIFETIME(AShooterProjectile,WorldZoneIndex);DOREPLIFETIME(AShooterProjectile,WorldPhaseIndex);DOREPLIFETIME(AShooterProjectile,bUsesWorldPhase);
}
bool AShooterProjectile::IsNetRelevantFor(const AActor* RealViewer,const AActor* ViewTarget,const FVector& SrcLocation) const
{
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->IsVisibleTo(this,RealViewer)) { return false; }
	return Super::IsNetRelevantFor(RealViewer,ViewTarget,SrcLocation);
}
UPrimitiveComponent* AShooterProjectile::GetPhaseCollision() const { return CollisionComponent; }
