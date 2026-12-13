// Copyright Epic Games, Inc. All Rights Reserved.


#include "ShooterWeapon.h"
#include "Kismet/KismetMathLibrary.h"
#include "Engine/World.h"
#include "ShooterProjectile.h"
#include "ShooterWeaponHolder.h"
#include "Components/SceneComponent.h"
#include "TimerManager.h"
#include "Animation/AnimInstance.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/Pawn.h"
#include "ShooterCharacter.h"
#include "Components/PointLightComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"
#include "Components/AudioComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/SkinnedMeshComponent.h"
#include "ShooterDroppedMagazine.h"
#include "Engine/StaticMesh.h"
#include "GameFramework/GameStateBase.h"
#include "Net/UnrealNetwork.h"
#include "ShooterImpactEffect.h"
#include "Components/DecalComponent.h"
#include "GameFramework/Character.h"
#include "World/FGWorldDirector.h"

namespace
{
	float SmoothRange(float A,float B,float Value)
	{
		const float T=FMath::Clamp((Value-A)/(B-A),0.0f,1.0f);
		return T*T*(3.0f-2.0f*T);
	}
	struct FReloadHandKey { float Time; FVector Position; };
	float RifleBoltTravel(float P)
	{
		return 6.5f*SmoothRange(.76f,.86f,P)*(1.0f-SmoothRange(.90f,.96f,P));
	}
	FVector SampleHandPath(float P,const TArray<FReloadHandKey>& Keys)
	{
		for (int32 I=1;I<Keys.Num();++I)
		{
			if (P<=Keys[I].Time) { return FMath::Lerp(Keys[I-1].Position,Keys[I].Position,SmoothRange(Keys[I-1].Time,Keys[I].Time,P)); }
		}
		return Keys.Last().Position;
	}
	struct FLauncherLoadPose { float Open; FVector Palm; FVector Round; float Cycle; bool bShowRound; };
	FLauncherLoadPose LauncherLoadPose(float P,int32 RoundCount,const FVector& HatchMount)
	{
		const float Open=SmoothRange(0.02f,0.18f,P)*(1.0f-SmoothRange(0.86f,0.97f,P));
		const FTransform Hatch(FQuat(FVector::YAxisVector,-HALF_PI*Open),HatchMount);
		const FVector Handle=Hatch.TransformPosition(FVector(1.0f,0,-2.5f));
		const FVector Pickup(18,4,-10);
		// The hatch's closed center is the real aperture center. Both the hand
		// and round use this frame, including the straight final insertion axis.
		const FVector Port=HatchMount-FVector(0,0,2.5f);
		const FVector Preload=Port+FVector(9,0,0);
		const FVector Seat=Port-FVector(5,0,0);
		const FVector GripOffset(0.4f,0,-2.0f);
		const float C=FMath::Frac(FMath::Clamp((P-0.26f)/0.52f,0.0f,0.99999f)*FMath::Max(1,RoundCount));
		FVector Round=FMath::Lerp(Pickup,Preload,SmoothRange(0.0f,0.28f,C));
		if (C>0.28f) { Round=FMath::Lerp(Preload,Seat,SmoothRange(0.28f,0.85f,C)); }
		FVector Palm=FMath::Lerp(Round,Pickup,SmoothRange(0.90f,1.0f,C))+GripOffset;
		if (P<0.26f) { Palm=FMath::Lerp(Handle,Pickup+GripOffset,SmoothRange(0.16f,0.26f,P)); }
		if (P>0.78f) { Palm=FMath::Lerp(Pickup+GripOffset,Handle,SmoothRange(0.78f,0.86f,P)); }
		return {Open,Palm,Round,C,P>0.26f && P<0.78f && C<0.90f};
	}
}

AShooterWeapon::AShooterWeapon()
{
	PrimaryActorTick.bCanEverTick = true;
	bReplicates=true;bNetUseOwnerRelevancy=true;SetNetUpdateFrequency(30);

	// create the root
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));

	// create the first person mesh
	FirstPersonMesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("First Person Mesh"));
	FirstPersonMesh->SetupAttachment(RootComponent);

	FirstPersonMesh->SetCollisionProfileName(FName("NoCollision"));
	FirstPersonMesh->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::FirstPerson);
	FirstPersonMesh->bOnlyOwnerSee = true;

	// create the third person mesh
	ThirdPersonMesh = CreateDefaultSubobject<USkeletalMeshComponent>(TEXT("Third Person Mesh"));
	ThirdPersonMesh->SetupAttachment(RootComponent);

	ThirdPersonMesh->SetCollisionProfileName(FName("NoCollision"));
	ThirdPersonMesh->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::WorldSpaceRepresentation);
	ThirdPersonMesh->bOwnerNoSee = true;
	MuzzleLight = CreateDefaultSubobject<UPointLightComponent>(TEXT("Muzzle Light"));
	MuzzleLight->SetupAttachment(FirstPersonMesh);
	MuzzleLight->SetLightColor(FLinearColor(1.0f, 0.47f, 0.12f));
	MuzzleLight->SetIntensity(0.0f);
	MuzzleLight->SetAttenuationRadius(260.0f);
	MuzzleLight->SetCastShadows(false);
	BodyPresentation=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Weapon Body"));
	MagazinePresentation=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Reload Magazine"));
	ActionPresentation=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Weapon Action"));
	RoundPresentation=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Held Grenade Round"));
	for (UStaticMeshComponent* Part : {BodyPresentation.Get(),MagazinePresentation.Get(),ActionPresentation.Get(),RoundPresentation.Get()})
	{
		Part->SetupAttachment(FirstPersonMesh);
		Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Part->SetOnlyOwnerSee(true);
		Part->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::FirstPerson);
		Part->SetCastShadow(false);
		Part->SetCanEverAffectNavigation(false);
	}
}

void AShooterWeapon::BeginPlay()
{
	Super::BeginPlay();
	TInlineComponentArray<UMeshComponent*> WeaponMeshes(this);
	for (UMeshComponent* Mesh : WeaponMeshes) { Mesh->SetReceivesDecals(false); }

	MagazineSize = FMath::Max(1, MagazineSize);
	if (HasAuthority()) { bActive=true;CurrentBullets=MagazineSize; }
	if (HasAuthority() && Cast<AShooterCharacter>(GetOwner()) && GetWorld()->GetMapName().EndsWith(TEXT("Lvl_GunFeel")))
	{
		TuningRandom.Initialize(static_cast<int32>(FGuid::NewGuid().A));
		TuningState.Initialize(TuningRandom);
	}
	MuzzleLight->AttachToComponent(FirstPersonMesh, FAttachmentTransformRules::SnapToTargetNotIncludingScale, MuzzleSocketName);
	if (BodyMeshAsset)
	{
		BodyPresentation->SetStaticMesh(BodyMeshAsset);
		MagazinePresentation->SetStaticMesh(MagazineMeshAsset);
		ActionPresentation->SetStaticMesh(ActionMeshAsset);
		RoundPresentation->SetStaticMesh(ReloadRoundMeshAsset);
		for (UStaticMeshComponent* Part : {BodyPresentation.Get(),MagazinePresentation.Get(),ActionPresentation.Get()})
		{
			for (int32 I=0;I<FirstPersonMesh->GetNumMaterials();++I) { Part->SetMaterial(I,FirstPersonMesh->GetMaterial(I)); }
		}
		if ((WeaponProfile==EShooterWeaponProfile::Launcher || WeaponProfile==EShooterWeaponProfile::Rifle) && ActionMeshAsset) { ActionPresentation->SetMaterial(0,ActionMeshAsset->GetMaterial(0)); }
		FirstPersonMesh->SetVisibility(false,false);
		FirstPersonMesh->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	}
	ResetReloadPresentation();
	InitializeOwner();
}

bool AShooterWeapon::InitializeOwner()
{
	if (WeaponOwner && IsValid(PawnOwner) && PawnOwner==GetOwner()) { return true; }
	WeaponOwner=Cast<IShooterWeaponHolder>(GetOwner());PawnOwner=Cast<APawn>(GetOwner());
	if (!WeaponOwner || !PawnOwner) { return false; }
	GetOwner()->OnDestroyed.AddUniqueDynamic(this,&AShooterWeapon::OnOwnerDestroyed);
	WeaponOwner->AttachWeaponMeshes(this);
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->RegisterPhaseActor(this); }
	return true;
}
void AShooterWeapon::OnRep_Owner() { Super::OnRep_Owner();InitializeOwner();OnRep_CombatState(); }
void AShooterWeapon::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME_CONDITION(AShooterWeapon,CurrentBullets,COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(AShooterWeapon,TuningState,COND_OwnerOnly);
	DOREPLIFETIME(AShooterWeapon,bActive);DOREPLIFETIME(AShooterWeapon,bReloading);
	DOREPLIFETIME(AShooterWeapon,ReloadStartTime);DOREPLIFETIME(AShooterWeapon,ActiveReloadDuration);
}

bool AShooterWeapon::ApplyTuning(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate,
	int32 PreviousExclusion, int32 ExpectedRevision)
{
	if (!HasAuthority() || !TuningState.TryApply(Action, Column, Candidate, PreviousExclusion, ExpectedRevision, TuningRandom))
	{
		return false;
	}
	ForceNetUpdate();
	return true;
}
void AShooterWeapon::OnRep_CombatState()
{
	if (!InitializeOwner()) { return; }
	SetActorHiddenInGame(!bActive);
	if (AShooterCharacter* Player=Cast<AShooterCharacter>(PawnOwner);Player && Player->GetCurrentWeapon()==this)
	{
		Player->UpdateWeaponHUD(CurrentBullets,MagazineSize);
		if (bReloading && !bReloadPresentationApplied) { Player->PlayReloadAnimation(ReloadAnimation,ActiveReloadDuration); }
		else if (!bReloading && bReloadPresentationApplied) { Player->StopReloadAnimation();ResetReloadPresentation(); }
		bReloadPresentationApplied=bReloading;
	}
}

void AShooterWeapon::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (MuzzleFlashRemaining > 0.0f)
	{
		MuzzleFlashRemaining = FMath::Max(0.0f, MuzzleFlashRemaining - DeltaSeconds);
		MuzzleLight->SetIntensity(400.0f * MuzzleFlashRemaining / 0.045f);
	}
}

void AShooterWeapon::EndPlay(EEndPlayReason::Type EndPlayReason)
{
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->UnregisterPhaseActor(this); }
	if (UWorld* World = GetWorld())
	{
		World->GetTimerManager().ClearTimer(RefireTimer);
		World->GetTimerManager().ClearTimer(ReloadTimer);
	}
	if (IsValid(GetOwner()))
	{
		GetOwner()->OnDestroyed.RemoveDynamic(this, &AShooterWeapon::OnOwnerDestroyed);
	}
	WeaponOwner = nullptr;
	if (IsValid(ReloadAudio)) { ReloadAudio->Stop(); }
	Super::EndPlay(EndPlayReason);
}

void AShooterWeapon::OnOwnerDestroyed(AActor* DestroyedActor)
{
	// ensure this weapon is destroyed when the owner is destroyed
	Destroy();
}

void AShooterWeapon::ActivateWeapon(const FName& OwnerTag)
{
	if (!WeaponOwner) { return; }
	bActive = true;
	// save the owner tag for perception noise detection
	NoiseOwnerTag = OwnerTag;

	// unhide this weapon
	SetActorHiddenInGame(false);

	// notify the owner
	WeaponOwner->OnWeaponActivated(this);
}

void AShooterWeapon::DeactivateWeapon()
{
	bActive = false;
	// ensure we're no longer firing this weapon while deactivated
	StopFiring();
	CancelReload();
	MuzzleFlashRemaining = 0.0f;
	MuzzleLight->SetIntensity(0.0f);

	// hide the weapon
	SetActorHiddenInGame(true);

	// notify the owner
	if (WeaponOwner) { WeaponOwner->OnWeaponDeactivated(this); }
}

void AShooterWeapon::StartFiring()
{
	if (!HasAuthority()) { return; }
	if (!bActive || !WeaponOwner || !IsValid(PawnOwner) || bIsFiring) { return; }
	// raise the firing flag
	bIsFiring = true;
	if (bReloading) { return; }

	// check how much time has passed since we last shot
	// this may be under the refire rate if the weapon shoots slow enough and the player is spamming the trigger
	const float TimeSinceLastShot = GetWorld()->GetTimeSeconds() - TimeOfLastShot;

	if (TimeSinceLastShot >= GetRefireInterval())
	{
		// fire the weapon right away
		Fire();

	} else {

		// Buffer a rapid press; releasing cancels the pending shot. The old
		// timer incorrectly waited elapsed time instead of remaining time.
		GetWorldTimerManager().SetTimer(RefireTimer, this, &AShooterWeapon::Fire, GetRefireInterval() - TimeSinceLastShot, false);

	}
}

void AShooterWeapon::StopFiring()
{
	// lower the firing flag
	bIsFiring = false;

	// clear the refire timer
	GetWorld()->GetTimerManager().ClearTimer(RefireTimer);
}

void AShooterWeapon::Fire()
{
	if (!HasAuthority()) { return; }
	// ensure the player still wants to fire. They may have let go of the trigger
	if (!bActive || !bIsFiring || bReloading || !WeaponOwner || !IsValid(PawnOwner) || !ProjectileClass)
	{
		return;
	}
	if (CurrentBullets <= 0) { StartReload(); return; }
	const float Remaining = GetRefireInterval() - (GetWorld()->GetTimeSeconds() - TimeOfLastShot);
	if (Remaining > KINDA_SMALL_NUMBER)
	{
		GetWorldTimerManager().SetTimer(RefireTimer, this, &AShooterWeapon::Fire, Remaining, false);
		return;
	}
	
	// fire a projectile at the target
	FireProjectile(WeaponOwner->GetWeaponTargetLocation());
	if (AShooterCharacter* Character=Cast<AShooterCharacter>(PawnOwner)) { Character->NotifyAuthoritativeShot(); }

	// update the time of our last shot
	TimeOfLastShot = GetWorld()->GetTimeSeconds();

	// make noise so the AI perception system can hear us
	MakeNoise(ShotLoudness, PawnOwner, PawnOwner->GetActorLocation(), ShotNoiseRange, NoiseOwnerTag);

	// are we full auto?
	if (CurrentBullets <= 0)
	{
		StartReload();
	}
	else if (bFullAuto)
	{
		// schedule the next shot
		GetWorld()->GetTimerManager().SetTimer(RefireTimer, this, &AShooterWeapon::Fire, GetRefireInterval(), false);
	} else {

		// for semi-auto weapons, schedule the cooldown notification
		GetWorld()->GetTimerManager().SetTimer(RefireTimer, this, &AShooterWeapon::FireCooldownExpired, GetRefireInterval(), false);

	}
}

void AShooterWeapon::FireCooldownExpired()
{
	// notify the owner
	bIsFiring = false;
	if (bActive && WeaponOwner) { WeaponOwner->OnSemiWeaponRefire(); }
}

void AShooterWeapon::StartReload()
{
	if (!HasAuthority()) { return; }
	if (!bActive || bReloading || !WeaponOwner || CurrentBullets >= MagazineSize) { return; }
	GetWorldTimerManager().ClearTimer(RefireTimer);
	if (AShooterCharacter* Character=Cast<AShooterCharacter>(PawnOwner); Character && !Character->PrepareReload(this)) { return; }
	bReloading = true;
	ReloadStartTime = GetWorld()->GetGameState() ? GetWorld()->GetGameState()->GetServerWorldTimeSeconds() : GetWorld()->GetTimeSeconds();
	RoundsToLoad=MagazineSize-CurrentBullets;
	bDroppedMagazineThisReload=false;
	ActiveReloadDuration = FMath::Max(0.15f, ReloadDuration + (CurrentBullets == 0 ? EmptyReloadExtraTime : 0.0f));
	if (WeaponProfile==EShooterWeaponProfile::Launcher) { ActiveReloadDuration+=FMath::Max(0,RoundsToLoad-1)*0.85f; }
	if (AShooterCharacter* Character = Cast<AShooterCharacter>(PawnOwner)) { Character->PlayReloadAnimation(ReloadAnimation, ActiveReloadDuration); }
	if (PawnOwner && PawnOwner->IsLocallyControlled() && ReloadSound)
	{
		ReloadAudio = UGameplayStatics::SpawnSound2D(this, ReloadSound, 0.7f, 1.0f / ActiveReloadDuration);
	}
	GetWorldTimerManager().SetTimer(ReloadTimer, this, &AShooterWeapon::FinishReload, ActiveReloadDuration, false);
	ForceNetUpdate();
}

void AShooterWeapon::CancelReload()
{
	GetWorldTimerManager().ClearTimer(ReloadTimer);
	bReloading = false;
	ResetReloadPresentation();
	if (IsValid(ReloadAudio)) { ReloadAudio->Stop(); }
	if (AShooterCharacter* Character = Cast<AShooterCharacter>(PawnOwner)) { Character->StopReloadAnimation(); }
}

float AShooterWeapon::GetReloadProgress() const
{
	const float Now=GetWorld() && GetWorld()->GetGameState() ? GetWorld()->GetGameState()->GetServerWorldTimeSeconds() : GetWorld() ? GetWorld()->GetTimeSeconds() : 0;
	return bReloading && GetWorld() ? FMath::Clamp((Now-ReloadStartTime)/FMath::Max(ActiveReloadDuration,.01f),0.0f,1.0f) : 0.0f;
}

void AShooterWeapon::FinishReload()
{
	if (!bActive || !WeaponOwner || !IsValid(PawnOwner)) { bReloading = false; return; }
	bReloading = false;
	CurrentBullets = MagazineSize;
	ForceNetUpdate();
	ResetReloadPresentation();
	if (AShooterCharacter* Character = Cast<AShooterCharacter>(PawnOwner)) { Character->StopReloadAnimation(); }
	WeaponOwner->UpdateWeaponHUD(CurrentBullets, MagazineSize);
	if (bIsFiring && bFullAuto) { Fire(); }
	else { bIsFiring = false; WeaponOwner->OnSemiWeaponRefire(); }
}

void AShooterWeapon::FireProjectile(const FVector& TargetLocation)
{
	// get the projectile transform
	FTransform ProjectileTransform = CalculateProjectileSpawnTransform(TargetLocation);
	
	// spawn the projectile
	FActorSpawnParameters SpawnParams;
	SpawnParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	SpawnParams.TransformScaleMethod = ESpawnActorScaleMethod::OverrideRootScale;
	SpawnParams.Owner = this;
	SpawnParams.Instigator = PawnOwner;

	AShooterProjectile* Projectile = GetWorld()->SpawnActor<AShooterProjectile>(ProjectileClass, ProjectileTransform, SpawnParams);

	// set the noise tag on the projectile
	if (!Projectile) { return; }
	Projectile->SetNoiseTag(NoiseOwnerTag);

	MulticastShotEffects();
	--CurrentBullets;ForceNetUpdate();
	WeaponOwner->UpdateWeaponHUD(CurrentBullets, MagazineSize);
}

void AShooterWeapon::MulticastShotEffects_Implementation() { if (GetNetMode()!=NM_DedicatedServer) { PlayShotEffects(); } }
void AShooterWeapon::RestoreMagazine(int32 Bullets)
{
	if (!HasAuthority()) { return; }StopFiring();CurrentBullets=FMath::Clamp(Bullets,0,MagazineSize);ForceNetUpdate();
}
void AShooterWeapon::BroadcastImpact(UPrimitiveComponent* Component,FVector Location,FVector Normal,bool Headshot,bool Confirmed,UMaterialInterface* Material)
{
	if (HasAuthority()) { MulticastImpact(Component,Location,Normal,Headshot,Confirmed,Material); }
}
void AShooterWeapon::MulticastImpact_Implementation(UPrimitiveComponent* Component,FVector_NetQuantize Location,FVector_NetQuantizeNormal Normal,bool Headshot,bool Confirmed,UMaterialInterface* Material)
{
	if (GetNetMode()==NM_DedicatedServer) { return; }
	if (Component && !Component->GetOwner()->IsA<ACharacter>() && Component->bReceivesDecals && Material)
	{
		FRotator Rotation=(-FVector(Normal)).Rotation();Rotation.Roll=FMath::FRandRange(-180.0f,180.0f);
		if (UDecalComponent* Mark=UGameplayStatics::SpawnDecalAttached(Material,FVector(2,3.5,3.5),Component,NAME_None,FVector(Location)+FVector(Normal)*.25f,Rotation,EAttachLocation::KeepWorldPosition,20)) { Mark->SetFadeScreenSize(.001f);Mark->SetFadeOut(17.5f,2.5f,false); }
	}
	if (AShooterImpactEffect* Effect=GetWorld()->SpawnActor<AShooterImpactEffect>(FVector(Location)+FVector(Normal),FRotator::ZeroRotator)) { Effect->InitializeImpact(Normal,Headshot && Confirmed,Confirmed); }
}
void AShooterWeapon::PlayShotEffects()
{
	if (!InitializeOwner()) { return; }
	// play the firing montage
	WeaponOwner->PlayFiringMontage(FiringMontage);

	// add recoil
	WeaponOwner->AddWeaponRecoil(FiringRecoil);
	// Possession may happen after BeginPlay. Pick the visible barrel at shot
	// time so player viewmodels and world NPCs both keep their correct flash.
	USkeletalMeshComponent* FlashMesh=PawnOwner->IsLocallyControlled() ? FirstPersonMesh : ThirdPersonMesh;
	if (MuzzleLight->GetAttachParent()!=FlashMesh) { MuzzleLight->AttachToComponent(FlashMesh,FAttachmentTransformRules::SnapToTargetNotIncludingScale,MuzzleSocketName); }
	if (PawnOwner->IsPlayerControlled() && PawnOwner->IsLocallyControlled())
	{
		MuzzleFlashRemaining = 0.045f;
		MuzzleLight->SetIntensity(400.0f);
		if (ShotSound)
		{
			UGameplayStatics::PlaySound2D(this, ShotSound, 0.85f, 0.97f + 0.015f * (ShotSequence++ % 5));
		}
	}
	else
	{
		MuzzleFlashRemaining=.045f;
		MuzzleLight->SetIntensity(400);
		if (ShotSound) { UGameplayStatics::PlaySoundAtLocation(this,ShotSound,ThirdPersonMesh->GetSocketLocation(MuzzleSocketName),.5f,1.0f); }
	}

}

FTransform AShooterWeapon::CalculateProjectileSpawnTransform(const FVector& TargetLocation) const
{
	// find the muzzle location
	const USkeletalMeshComponent* FiringMesh=PawnOwner && !PawnOwner->IsLocallyControlled() ? ThirdPersonMesh : FirstPersonMesh;
	const FVector MuzzleLoc = FiringMesh->GetSocketLocation(MuzzleSocketName);

	// calculate the spawn location ahead of the muzzle
	const FVector SpawnLoc = MuzzleLoc + ((TargetLocation - MuzzleLoc).GetSafeNormal() * MuzzleOffset);

	// find the aim rotation vector while applying some variance to the target 
	const AShooterCharacter* Character = Cast<AShooterCharacter>(PawnOwner);
	const float Spread = FMath::Clamp(AimVariance, 0.0f, 4.0f) * (Character && Character->IsAimingDownSights() ? 0.25f : 1.0f);
	const FRotator AimRot = FMath::VRandCone((TargetLocation - SpawnLoc).GetSafeNormal(), FMath::DegreesToRadians(Spread)).Rotation();

	// return the built transform
	return FTransform(AimRot, SpawnLoc, FVector::OneVector);
}

const TSubclassOf<UAnimInstance>& AShooterWeapon::GetFirstPersonAnimInstanceClass() const
{
	return FirstPersonAnimInstanceClass;
}

const TSubclassOf<UAnimInstance>& AShooterWeapon::GetThirdPersonAnimInstanceClass() const
{
	return ThirdPersonAnimInstanceClass;
}

void AShooterWeapon::ResetReloadPresentation()
{
	bMagazineDetached=false;
	ActionTravel=0.0f;
	MagazinePresentation->SetRelativeLocationAndRotation(MagazineMountLocation,FQuat::Identity);
	MagazinePresentation->SetVisibility(MagazineMeshAsset!=nullptr);
	ActionPresentation->SetRelativeLocationAndRotation(ActionMountLocation,FQuat::Identity);
	RoundPresentation->SetVisibility(false);
}

bool AShooterWeapon::GetReloadPalmTarget(FVector& OutWorldTarget,float& OutWeight) const
{
	if (!bReloading || !BodyMeshAsset) { OutWeight=0.0f; return false; }
	const float P=GetReloadProgress();
	OutWeight=SmoothRange(0.0f,WeaponProfile==EShooterWeaponProfile::Rifle ? 0.035f : 0.10f,P)*(1.0f-SmoothRange(WeaponProfile==EShooterWeaponProfile::Pistol ? .97f : .91f,1.0f,P));
	FVector Target;
	if (WeaponProfile==EShooterWeaponProfile::Rifle)
	{
		const FVector Handle=ActionMountLocation+FVector(4.8f,0,.25f);
		Target=SampleHandPath(P,{{0.0f,{0,14.5f,-4.5f}},{.06f,{0,14.5f,-4.5f}},
			{.15f,{3,14,-18}},{.18f,{4,11,-22}},{.28f,{12,3,-24}},{.34f,{12,3,-24}},
			{.44f,{12,22,-4}},{.54f,{5,18,-8}},{.58f,{0,14.5f,-8}},
			{.64f,{0,14.5f,-4.5f}},{.66f,{0,14.5f,-4.5f}},
			{.72f,Handle},{.86f,Handle-FVector(0,6.5f,0)},
			{.90f,Handle-FVector(0,6.5f,0)},{.95f,Handle+FVector(3,-6.5f,2)},
			{.99f,{-2,28,1}},{1.0f,{-2,28,1}}});
		if (P>=.72f && P<=.90f) { Target=Handle-FVector(0,RifleBoltTravel(P),0); }
	}
	else if (WeaponProfile==EShooterWeaponProfile::Pistol)
	{
		Target=SampleHandPath(P,{{0.0f,{2,-1.25f,-2.5f}},{0.12f,{2,-1.25f,-2.5f}},{0.23f,{3,-1,-12}},{0.29f,{5,-3,-18}},{0.40f,{6,-4,-16}},{0.52f,{2,-1.25f,-7}},{0.66f,{2,-1.25f,-2.5f}},{0.72f,{2,-1.25f,-2.5f}},{0.79f,{1,-2,10}},{0.92f,{1,-5.4f,10}},{0.96f,{5,-6.5f,12}},{1.0f,{0,4,-5}}});
		if (P>=.79f && P<=.92f)
		{
			const float Pull=SmoothRange(.79f,.90f,P)*3.4f;
			Target=FVector(1,-2-FMath::Max(CurrentBullets==0 ? 2.2f : 0.0f,Pull),10);
		}
	}
	else
	{
		Target=LauncherLoadPose(P,RoundsToLoad,ActionMountLocation).Palm;
	}
	OutWorldTarget=FirstPersonMesh->GetComponentTransform().TransformPosition(Target);
	return true;
}

void AShooterWeapon::DropSpentMagazine()
{
	if (bDroppedMagazineThisReload || !MagazineMeshAsset || !PawnOwner || !PawnOwner->IsLocallyControlled()) { return; }
	bDroppedMagazineThisReload=true;
	FActorSpawnParameters Params;
	Params.Owner=PawnOwner;
	Params.SpawnCollisionHandlingOverride=ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	if (AShooterDroppedMagazine* Drop=GetWorld()->SpawnActor<AShooterDroppedMagazine>(MagazinePresentation->GetComponentLocation(),MagazinePresentation->GetComponentRotation(),Params))
	{
		Drop->InitializeMagazine(MagazineMeshAsset,MagazinePresentation->GetMaterial(0),PawnOwner->GetVelocity()+PawnOwner->GetActorRightVector()*-30.0f+FVector(0,0,-60));
	}
}

void AShooterWeapon::UpdateReloadPresentation(USkinnedMeshComponent* Arms)
{
	if (!BodyMeshAsset || !Arms) { return; }
	if (!bReloading)
	{
		ResetReloadPresentation();
		if (WeaponProfile==EShooterWeaponProfile::Pistol)
		{
			const float Age=GetWorld()->GetTimeSeconds()-TimeOfLastShot;
			ActionTravel=CurrentBullets==0 ? 2.2f : Age<0.11f ? FMath::Sin(PI*Age/0.11f)*1.6f : 0.0f;
			ActionPresentation->SetRelativeLocation(ActionMountLocation+FVector(0,-ActionTravel,0));
		}
		return;
	}
	const float P=GetReloadProgress();
	const FTransform Gun=FirstPersonMesh->GetComponentTransform();
	const FVector Palm=WeaponProfile==EShooterWeaponProfile::Rifle ? Arms->GetSocketTransform(TEXT("hand_l")).TransformPosition(FVector(10,-2.6f,0)) : FMath::Lerp(Arms->GetSocketLocation(TEXT("hand_l")),Arms->GetSocketLocation(TEXT("middle_01_l")),0.65f);
	if (WeaponProfile==EShooterWeaponProfile::Launcher)
	{
		const FLauncherLoadPose Load=LauncherLoadPose(P,RoundsToLoad,ActionMountLocation);
		MagazinePresentation->SetRelativeLocationAndRotation(MagazineMountLocation,FQuat::Identity);
		ActionPresentation->SetRelativeLocationAndRotation(ActionMountLocation,FQuat(FVector::YAxisVector,-HALF_PI*Load.Open));
		const FVector Held=Gun.InverseTransformPosition(Palm)-FVector(0.4f,0,-2.0f);
		// Settle onto the port axis before the nose reaches the opening. Once
		// aligned, IK lag must not steer the grenade through the receiver wall.
		RoundPresentation->SetRelativeLocationAndRotation(FMath::Lerp(Held,Load.Round,SmoothRange(0.12f,0.28f,Load.Cycle)),FQuat(FVector::YAxisVector,-HALF_PI));
		RoundPresentation->SetVisibility(Load.bShowRound);
		bMagazineDetached=false;
		ActionTravel=Load.Open;
		return;
	}
	const bool bPistol=WeaponProfile==EShooterWeaponProfile::Pistol;
	const float Release=bPistol ? 0.28f : 0.18f;
	const float NewMagazine=bPistol ? 0.40f : 0.33f;
	const float SeatStart=bPistol ? 0.58f : 0.56f;
	const float SeatEnd=0.66f;
	const FVector Held=Palm+Gun.TransformVectorNoScale(FVector(bPistol ? -2 : 0,0,bPistol ? 3.3f : 5.6f));
	const FVector Mount=Gun.TransformPosition(MagazineMountLocation);
	const float Detach=bPistol ? SmoothRange(.10f,.17f,P)*(1.0f-SmoothRange(SeatStart,SeatEnd,P)) : SmoothRange(.06f,.11f,P)*(1.0f-SmoothRange(.635f,.64f,P));
	const float CarryTilt=bPistol ? 0.0f : FMath::DegreesToRadians(12.0f)*Detach*(1.0f-SmoothRange(.50f,.64f,P));
	const FQuat MagazineRotation=Gun.GetRotation()*FQuat(FVector::XAxisVector,CarryTilt);
	const FVector AlignedHeld=bPistol ? Held : Palm+MagazineRotation.RotateVector(FVector(0,0,5.6f)*Gun.GetScale3D());
	MagazinePresentation->SetWorldLocationAndRotation(FMath::Lerp(Mount,AlignedHeld,Detach),MagazineRotation);
	if (P>=Release) { DropSpentMagazine(); }
	MagazinePresentation->SetVisibility(P<Release || P>=NewMagazine);
	bMagazineDetached=P>(bPistol ? 0.12f : 0.08f) && P<SeatEnd;
	if (bPistol)
	{
		const float Pull=SmoothRange(.79f,.90f,P)*(1.0f-SmoothRange(.92f,.97f,P));
		ActionTravel=FMath::Max(CurrentBullets==0 && P<.90f ? 2.2f : 0.0f,Pull*3.4f);
		ActionPresentation->SetRelativeLocation(ActionMountLocation+FVector(0,-ActionTravel,0));
	}
	else
	{
		ActionTravel=RifleBoltTravel(P);
		ActionPresentation->SetRelativeLocation(ActionMountLocation+FVector(0,-ActionTravel,0));
	}
}
