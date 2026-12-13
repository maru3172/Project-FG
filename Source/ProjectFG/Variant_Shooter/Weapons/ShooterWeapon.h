// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ShooterWeaponHolder.h"
#include "ShooterWeaponTuning.h"
#include "Animation/AnimInstance.h"
#include "ShooterWeapon.generated.h"

class IShooterWeaponHolder;
class AShooterProjectile;
class USkeletalMeshComponent;
class UAnimMontage;
class UAnimInstance;
class USoundBase;
class UPointLightComponent;
class UAudioComponent;
class UAnimSequenceBase;
class UStaticMesh;
class UStaticMeshComponent;
class USkinnedMeshComponent;
class UPrimitiveComponent;
class UMaterialInterface;

UENUM(BlueprintType)
enum class EShooterWeaponProfile : uint8
{
	Rifle,
	Pistol,
	Launcher
};

/**
 *  Base class for a simple first person shooter weapon
 *  Provides both first person and third person perspective meshes
 *  Handles ammo and firing logic
 *  Interacts with the weapon owner through the ShooterWeaponHolder interface
 */
UCLASS(abstract)
class PROJECTFG_API AShooterWeapon : public AActor
{
	GENERATED_BODY()
	
	/** First person perspective mesh */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Components", meta = (AllowPrivateAccess = "true"))
	USkeletalMeshComponent* FirstPersonMesh;

	/** Third person perspective mesh */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Components", meta = (AllowPrivateAccess = "true"))
	USkeletalMeshComponent* ThirdPersonMesh;

	UPROPERTY(VisibleAnywhere, Category="Components")
	TObjectPtr<UPointLightComponent> MuzzleLight;
	UPROPERTY(VisibleAnywhere, Category="Components")
	TObjectPtr<UStaticMeshComponent> BodyPresentation;
	UPROPERTY(VisibleAnywhere, Category="Components")
	TObjectPtr<UStaticMeshComponent> MagazinePresentation;
	UPROPERTY(VisibleAnywhere, Category="Components")
	TObjectPtr<UStaticMeshComponent> ActionPresentation;
	UPROPERTY(VisibleAnywhere, Category="Components")
	TObjectPtr<UStaticMeshComponent> RoundPresentation;

	UPROPERTY(Transient, Replicated)
	FShooterWeaponTuningState TuningState;
	FRandomStream TuningRandom;

protected:
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel")
	EShooterWeaponProfile WeaponProfile = EShooterWeaponProfile::Rifle;
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Reload Parts")
	TObjectPtr<UStaticMesh> BodyMeshAsset;
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Reload Parts")
	TObjectPtr<UStaticMesh> MagazineMeshAsset;
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Reload Parts")
	TObjectPtr<UStaticMesh> ActionMeshAsset;
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Reload Parts")
	TObjectPtr<UStaticMesh> ReloadRoundMeshAsset;
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Reload Parts")
	FVector MagazineMountLocation = FVector::ZeroVector;
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Reload Parts")
	FVector ActionMountLocation = FVector::ZeroVector;
	bool bDroppedMagazineThisReload = false;
	bool bMagazineDetached = false;
	int32 RoundsToLoad = 0;
	float ActionTravel = 0.0f;

	/** Rear sight center in the weapon mesh's local space. */
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Aim")
	FVector SightLocation = FVector(0.0f,1.8f,16.2f);
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Aim", meta=(ClampMin="10"))
	float SightEyeRelief = 28.0f;

	/** Cast pointer to the weapon owner */
	IShooterWeaponHolder* WeaponOwner;

	/** Type of projectiles this weapon will shoot */
	UPROPERTY(EditAnywhere, Category="Ammo")
	TSubclassOf<AShooterProjectile> ProjectileClass;

	/** Number of bullets in a magazine */
	UPROPERTY(EditAnywhere, Category="Ammo", meta = (ClampMin = 0, ClampMax = 100))
	int32 MagazineSize = 10;

	/** Number of bullets in the current magazine */
	UPROPERTY(ReplicatedUsing=OnRep_CombatState)
	int32 CurrentBullets = 0;
	
	/** Animation montage to play when firing this weapon */
	UPROPERTY(EditAnywhere, Category="Animation")
	UAnimMontage* FiringMontage;

	/** AnimInstance class to set for the first person character mesh when this weapon is active */
	UPROPERTY(EditAnywhere, Category="Animation")
	TSubclassOf<UAnimInstance> FirstPersonAnimInstanceClass;

	/** AnimInstance class to set for the third person character mesh when this weapon is active */
	UPROPERTY(EditAnywhere, Category="Animation")
	TSubclassOf<UAnimInstance> ThirdPersonAnimInstanceClass;

	/** Cone half-angle for variance while aiming */
	UPROPERTY(EditAnywhere, Category="Aim", meta = (ClampMin = 0, ClampMax = 90, Units = "Degrees"))
	float AimVariance = 0.0f;

	/** Amount of firing recoil to apply to the owner */
	UPROPERTY(EditAnywhere, Category="Aim", meta = (ClampMin = 0, ClampMax = 100))
	float FiringRecoil = 0.0f;

	/** Name of the first person muzzle socket where projectiles will spawn */
	UPROPERTY(EditAnywhere, Category="Aim")
	FName MuzzleSocketName;

	/** Distance ahead of the muzzle that bullets will spawn at */
	UPROPERTY(EditAnywhere, Category="Aim", meta = (ClampMin = 0, ClampMax = 1000, Units = "cm"))
	float MuzzleOffset = 10.0f;

	/** If true, this weapon will automatically fire at the refire rate */
	UPROPERTY(EditAnywhere, Category="Refire")
	bool bFullAuto = false;

	/** Time between shots for this weapon. Affects both full auto and semi auto modes */
	UPROPERTY(EditAnywhere, Category="Refire", meta = (ClampMin = 0, ClampMax = 5, Units = "s"))
	float RefireRate = 0.5f;

	/** Game time of last shot fired, used to enforce refire rate on semi auto */
	float TimeOfLastShot = -100.0f;

	/** If true, the weapon is currently firing */
	bool bIsFiring = false;

	/** Timer to handle full auto refiring */
	FTimerHandle RefireTimer;
	FTimerHandle ReloadTimer;
	UPROPERTY(ReplicatedUsing=OnRep_CombatState) bool bReloading = false;
	UPROPERTY(ReplicatedUsing=OnRep_CombatState) bool bActive = false;
	UPROPERTY(Replicated) float ReloadStartTime = 0.0f;
	UPROPERTY(Replicated) float ActiveReloadDuration = 0.0f;
	float MuzzleFlashRemaining = 0.0f;
	int32 ShotSequence = 0;

	/** A short magazine swap; empty reload has an extra mechanical beat. */
	UPROPERTY(EditAnywhere, Category="Weapon Feel|Reload", meta=(ClampMin="0.15"))
	float ReloadDuration = 1.15f;

	UPROPERTY(EditAnywhere, Category="Weapon Feel|Reload", meta=(ClampMin="0.0"))
	float EmptyReloadExtraTime = 0.3f;

	UPROPERTY(EditAnywhere, Category="Animation")
	TObjectPtr<UAnimSequenceBase> ReloadAnimation;
	UPROPERTY(EditAnywhere, Category="Animation")
	TObjectPtr<UAnimSequenceBase> SprintAnimation;
	UPROPERTY(EditAnywhere, Category="Animation")
	TObjectPtr<UAnimSequenceBase> EquipAnimation;

	UPROPERTY(EditAnywhere, Category="Weapon Feel|Audio")
	TObjectPtr<USoundBase> ShotSound;

	UPROPERTY(EditAnywhere, Category="Weapon Feel|Audio")
	TObjectPtr<USoundBase> ReloadSound;

	UPROPERTY(Transient)
	TObjectPtr<UAudioComponent> ReloadAudio;

	/** Cast pawn pointer to the owner for AI perception system interactions */
	TObjectPtr<APawn> PawnOwner;

	/** Loudness of the shot for AI perception system interactions */
	UPROPERTY(EditAnywhere, Category="Perception", meta = (ClampMin = 0, ClampMax = 100))
	float ShotLoudness = 1.0f;

	/** Max range of shot AI perception noise */
	UPROPERTY(EditAnywhere, Category="Perception", meta = (ClampMin = 0, ClampMax = 100000, Units = "cm"))
	float ShotNoiseRange = 300.0f;

	/** Tag to apply to noise generated by shooting this weapon */
	UPROPERTY(EditAnywhere, Category="Perception")
	FName NoiseOwnerTag = FName("Shot");

public:	

	/** Constructor */
	AShooterWeapon();
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	virtual void OnRep_Owner() override;
	bool InitializeOwner();
	void RestoreMagazine(int32 Bullets);
	void BroadcastImpact(UPrimitiveComponent* Component,FVector Location,FVector Normal,bool Headshot,bool Confirmed,UMaterialInterface* Material);

protected:
	
	/** Gameplay initialization */
	virtual void BeginPlay() override;

	/** Gameplay Cleanup */
	virtual void EndPlay(EEndPlayReason::Type EndPlayReason) override;

protected:

	/** Called when the weapon's owner is destroyed */
	UFUNCTION()
	void OnOwnerDestroyed(AActor* DestroyedActor);

public:

	/** Activates this weapon and gets it ready to fire */
	void ActivateWeapon(const FName& OwnerTag);

	/** Deactivates this weapon */
	void DeactivateWeapon();

	/** Start firing this weapon */
	void StartFiring();

	/** Stop firing this weapon */
	void StopFiring();

	UFUNCTION(BlueprintCallable, Category="Weapon")
	void StartReload();
	void CancelReload();

	UFUNCTION(BlueprintPure, Category="Weapon")
	bool IsReloading() const { return bReloading; }
	/** Called after the paired arms/weapon pose has been evaluated. */
	void UpdateReloadPresentation(USkinnedMeshComponent* Arms);
	bool GetReloadPalmTarget(FVector& OutWorldTarget, float& OutWeight) const;
	void ResetReloadPresentation();
	void DropSpentMagazine();
	UFUNCTION(BlueprintPure, Category="Weapon")
	bool IsMagazineDetached() const { return bMagazineDetached; }
	UFUNCTION(BlueprintPure, Category="Weapon")
	float GetActionTravel() const { return ActionTravel; }
	UFUNCTION(BlueprintPure, Category="Weapon")
	UStaticMeshComponent* GetMagazinePresentation() const { return MagazinePresentation; }
	UFUNCTION(BlueprintPure, Category="Weapon")
	UStaticMeshComponent* GetActionPresentation() const { return ActionPresentation; }
	UFUNCTION(BlueprintPure, Category="Weapon")
	UStaticMeshComponent* GetRoundPresentation() const { return RoundPresentation; }

	UFUNCTION(BlueprintPure, Category="Weapon")
	float GetReloadProgress() const;

	bool IsFullAuto() const { return bFullAuto; }
	EShooterWeaponProfile GetWeaponProfile() const { return WeaponProfile; }
	UFUNCTION(BlueprintPure, Category="Weapon Tuning")
	const FShooterWeaponTuningState& GetTuningState() const { return TuningState; }
	bool ApplyTuning(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate, int32 PreviousExclusion,
		int32 ExpectedRevision);
	FVector GetSightLocation() const { return SightLocation; }
	float GetSightEyeRelief() const { return SightEyeRelief; }
	FName GetMuzzleSocketName() const { return MuzzleSocketName; }
	UAnimSequenceBase* GetSprintAnimation() const { return SprintAnimation; }
	UAnimSequenceBase* GetReloadAnimation() const { return ReloadAnimation; }
	UAnimSequenceBase* GetEquipAnimation() const { return EquipAnimation; }
	bool IsTriggerHeld() const { return bIsFiring; }
	float GetRefireInterval() const { return FMath::Max(RefireRate, 0.035f); }

protected:

	/** Fire the weapon */
	virtual void Fire();

	/** Called when the refire rate time has passed while shooting semi auto weapons */
	void FireCooldownExpired();
	void FinishReload();
	UFUNCTION() void OnRep_CombatState();
	UFUNCTION(NetMulticast,Unreliable) void MulticastShotEffects();
	UFUNCTION(NetMulticast,Unreliable) void MulticastImpact(UPrimitiveComponent* Component,FVector_NetQuantize Location,FVector_NetQuantizeNormal Normal,bool Headshot,bool Confirmed,UMaterialInterface* Material);
	void PlayShotEffects();
	bool bReloadPresentationApplied=false;

	/** Fire a projectile towards the target location */
	virtual void FireProjectile(const FVector& TargetLocation);

	/** Calculates the spawn transform for projectiles shot by this weapon */
	FTransform CalculateProjectileSpawnTransform(const FVector& TargetLocation) const;

public:

	/** Returns the first person mesh */
	UFUNCTION(BlueprintPure, Category="Weapon")
	USkeletalMeshComponent* GetFirstPersonMesh() const { return FirstPersonMesh; };

	/** Returns the third person mesh */
	UFUNCTION(BlueprintPure, Category="Weapon")
	USkeletalMeshComponent* GetThirdPersonMesh() const { return ThirdPersonMesh; };

	/** Returns the first person anim instance class */
	const TSubclassOf<UAnimInstance>& GetFirstPersonAnimInstanceClass() const;

	/** Returns the third person anim instance class */
	const TSubclassOf<UAnimInstance>& GetThirdPersonAnimInstanceClass() const;

	/** Returns the magazine size */
	UFUNCTION(BlueprintPure, Category="Weapon")
	int32 GetMagazineSize() const { return MagazineSize; };

	/** Returns the current bullet count */
	UFUNCTION(BlueprintPure, Category="Weapon")
	int32 GetBulletCount() const { return CurrentBullets; }
};
