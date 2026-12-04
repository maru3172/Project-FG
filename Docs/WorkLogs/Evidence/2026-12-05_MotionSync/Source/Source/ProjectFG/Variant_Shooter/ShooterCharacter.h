// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "World/FGRegionSessionTypes.h"
#include "ProjectFGCharacter.h"
#include "ShooterWeaponHolder.h"
#include "ShooterMotionState.h"
#include "ShooterCharacter.generated.h"

class AShooterWeapon;
class UInputAction;
class UInputComponent;
class UPawnNoiseEmitterComponent;
class USoundBase;
class UAnimSequenceBase;
class UAnimMontage;
class UShooterViewmodelComponent;
class UPoseableMeshComponent;
class USkeletalMesh;
class UFGHoverBikeComponent;
class UShooterThirdPersonPresentation;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_TwoParams(FBulletCountUpdatedDelegate, int32, MagazineSize, int32, Bullets);
DECLARE_DYNAMIC_MULTICAST_DELEGATE_OneParam(FDamagedDelegate, float, LifePercent);

/**
 *  A player controllable first person shooter character
 *  Manages a weapon inventory through the IShooterWeaponHolder interface
 *  Manages health and death
 */
UCLASS(abstract)
class PROJECTFG_API AShooterCharacter : public AProjectFGCharacter, public IShooterWeaponHolder
{
	GENERATED_BODY()
	
	/** AI Noise emitter component */
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly, Category="Components", meta = (AllowPrivateAccess = "true"))
	UPawnNoiseEmitterComponent* PawnNoiseEmitter;
	UPROPERTY(VisibleAnywhere, Category="Components")
	TObjectPtr<UShooterViewmodelComponent> Viewmodel;
	UPROPERTY(VisibleAnywhere, Category="Components")
	TObjectPtr<UPoseableMeshComponent> ArmsPresentation;
	UPROPERTY(VisibleAnywhere,Category="Components") TObjectPtr<UShooterThirdPersonPresentation> ThirdPersonPresentation;
	UPROPERTY(VisibleAnywhere,Category="Transport") TObjectPtr<UFGHoverBikeComponent> HoverBike;

protected:
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Arms")
	TObjectPtr<USkeletalMesh> ArmsMeshAsset;

	/** Fire weapon input action */
	UPROPERTY(EditAnywhere, Category ="Input")
	UInputAction* FireAction;

	/** Switch weapon input action */
	UPROPERTY(EditAnywhere, Category ="Input")
	UInputAction* SwitchWeaponAction;

	/** Name of the first person mesh weapon socket */
	UPROPERTY(EditAnywhere, Category ="Weapons")
	FName FirstPersonWeaponSocket = FName("HandGrip_R");

	/** Name of the third person mesh weapon socket */
	UPROPERTY(EditAnywhere, Category ="Weapons")
	FName ThirdPersonWeaponSocket = FName("HandGrip_R");

	/** Max distance to use for aim traces */
	UPROPERTY(EditAnywhere, Category ="Aim", meta = (ClampMin = 0, ClampMax = 100000, Units = "cm"))
	float MaxAimDistance = 10000.0f;

	/** Max HP this character can have */
	UPROPERTY(EditAnywhere, Replicated, Category="Health")
	float MaxHP = 500.0f;

	/** Current HP remaining to this character */
	UPROPERTY(ReplicatedUsing=OnRep_CurrentHP)
	float CurrentHP = 0.0f;
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Health|Recovery", meta=(ClampMin="0"))
	float HealthRecoveryDelay = 5.0f;
	UPROPERTY(EditDefaultsOnly, BlueprintReadOnly, Category="Health|Recovery", meta=(ClampMin="0",ClampMax="1"))
	float HealthRecoveryFractionPerSecond = .06f;
	float LastHealthDamageTime = -1000.0f;
	int32 HealthDamageEvents = 0;
	UFUNCTION() void OnRep_CurrentHP();

	/** Team ID for this character*/
	UPROPERTY(EditAnywhere, Category="Team")
	uint8 TeamByte = 0;

	/** Actor tag to grant this character when it dies */
	UPROPERTY(EditAnywhere, Category="Team")
	FName DeathTag = FName("Dead");

	/** Tag to pass to weapons and projectiles to identify their AI perception noise as player-generated */
	UPROPERTY(EditAnywhere, Category="Tags")
	FName PlayerTag = FName("Player");

	/** List of weapons picked up by the character */
	UPROPERTY(Transient,ReplicatedUsing=OnRep_Inventory)
	TArray<TObjectPtr<AShooterWeapon>> OwnedWeapons;

	/** Weapon currently equipped and ready to shoot with */
	UPROPERTY(Transient,ReplicatedUsing=OnRep_Inventory)
	TObjectPtr<AShooterWeapon> CurrentWeapon;

	/** Starter weapon for the hands-on gun feel prototype; pickups still work. */
	UPROPERTY(EditDefaultsOnly, Category="Weapons")
	TSoftClassPtr<AShooterWeapon> StartingWeapon;

	UPROPERTY(EditDefaultsOnly, Category="Weapons")
	TArray<TSoftClassPtr<AShooterWeapon>> AdditionalStartingWeapons;

	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Audio")
	TObjectPtr<USoundBase> HitConfirmSound;

	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Audio")
	TObjectPtr<USoundBase> KillConfirmSound;
	UPROPERTY(EditDefaultsOnly, Category="Weapon Feel|Audio")
	TObjectPtr<USoundBase> HeadshotConfirmSound;

	UPROPERTY(EditAnywhere, Category="Weapon Feel", meta=(ClampMin="0", ClampMax="2"))
	float FeedbackIntensity = 0.75f;

	/** Independent from weapon kick: zero disables all shot-induced camera motion. */
	UPROPERTY(EditAnywhere, Category="Weapon Feel", meta=(ClampMin="0", ClampMax="1"))
	float CameraRecoilScale = 0.65f;
	UPROPERTY(EditAnywhere, Category="Weapon Feel|Switch", meta=(ClampMin="0.1"))
	float WeaponStowDuration = 0.36f;
	UPROPERTY(EditAnywhere, Category="Weapon Feel|Switch", meta=(ClampMin="0.1"))
	float WeaponDrawDuration = 0.48f;

	bool bAimHeld = false;
	TWeakObjectPtr<AShooterWeapon> PendingReloadWeapon;
	bool bSprintHeld = false;
	float ForwardMoveInput = 0.0f;
	float AimBlend = 0.0f;
	float BaseFieldOfView = 90.0f;
	float BaseFirstPersonFOV = 70.0f;
	float BaseWalkSpeed = 600.0f;
	float WeaponKick = 0.0f;
	float WeaponKickVelocity = 0.0f;
	float CameraPunch = 0.0f;
	float ShotBloom = 0.0f;
	float SwayYaw = 0.0f;
	float SwayPitch = 0.0f;
	float MovementPhase = 0.0f;
	float MovementBlend = 0.0f;
	float SprintBlend = 0.0f;
	float SprintGroundSwayBlend = 1.0f;
	float AirCarryOffset = 0.0f;
	float AirCarryVelocity = 0.0f;
	float SprintFireReadyTime = -1.0f;
	float ReloadHandBlend = 0.0f;
	FVector ReloadHandLocalTarget = FVector::ZeroVector;
	float HitFeedbackRemaining = 0.0f;
	float LastConfirmedDamage = 0.0f;
	bool bLastHitKilled = false;
	bool bLastHitHeadshot = false;
	bool bWeaponLoadoutReady = false;
	UPROPERTY(ReplicatedUsing=OnRep_SwitchState) bool bSwitchingWeapons = false;
	bool bWantsToFire = false;
	int32 PendingWeaponSlot = INDEX_NONE;
	FTimerHandle WeaponSwitchTimer;
	UPROPERTY(ReplicatedUsing=OnRep_SwitchState) bool bDrawingWeapon = false;
	UPROPERTY(Replicated) float SwitchPhaseStartTime = 0.0f;
	void CommitWeaponSwitch();
	void FinishWeaponSwitch();
	int32 FeedbackShotIndex = 0;
	FTransform WeaponRestTransform;
	FTransform FirstPersonRestTransform;
	FTransform ReloadWeaponCameraTransform;
	FTransform HeldWeaponCameraTransform;
	bool bHeldPoseReady=false;
	float HeldPoseReadyTime=0;
	bool bSprintPresentationActive=false;
	bool bSprintSwitchCarry=false;
	float TransportWeaponReadyTime=-1;
	FTimerHandle TransportWeaponTimer;
	bool IsWeaponInputReady() const;
	void FinishTransportTransition();
	UFUNCTION() void OnRep_Inventory();
	UFUNCTION() void OnRep_SwitchState();
	UFUNCTION(Server,Reliable) void ServerSetTrigger(bool Held,FRotator View);
	UFUNCTION(Server,Reliable) void ServerRequestReload();
	UFUNCTION(Server,Reliable) void ServerEquipSlot(int32 Slot);
	UFUNCTION(Server,Reliable) void ServerSetAim(bool Held,FRotator View);
	UFUNCTION(Server,Reliable) void ServerSetSprint(bool Held);
	UFUNCTION(Server,Unreliable) void ServerUpdateAim(FRotator View);
	UFUNCTION(Client,Reliable) void ClientConfirmHit(float Damage,bool Killed,FVector_NetQuantize Location,bool Headshot);
	TWeakObjectPtr<AShooterWeapon> PresentedWeapon;
	bool bSwitchPresentationApplied=false;
	bool bDeathPresented=false;
	float NextAimUpdateTime=0;
	bool bServerSprintCarry=false;
	bool bGameplaySprinting=false;
	UPROPERTY(Replicated) FFGShooterMotionState MotionState;
	float LastMotionRotationPublishTime=-1;
	FRotator LastSentMotionView=FRotator::ZeroRotator;
	bool bHasSentMotionView=false;
	void UpdateCombatMovement(float DeltaSeconds);
	void FillMotionState(FFGShooterMotionState& State) const;
	void PublishMotionState();
	bool bLocalArmsInitialized=false;
	void SetupLocalPresentation();
	virtual void PawnClientRestart() override;
	virtual void OnRep_PlayerState() override;
	virtual void UnPossessed() override;
	float GetCombatTime() const;
	void ApplyRemoteView(FRotator View);
	bool bGripPoseReady=false;
	bool bElbowsReady=false;
	FTransform HeldHandGrips[2];
	FQuat HeldForearmRotations[2];
	FVector HeldForearmAxes[2];
	FVector HeldPalmOffsets[2];
	FVector SmoothedElbowsCamera[2];
	FQuat SmoothedForearmsCamera[2];
	FVector ForearmLocalAxes[2];
	float HeldForearmLengths[2]={0,0};
	TMap<FName,FQuat> HeldFingerRotations;
	void CaptureGripPose();
	FTransform SwitchWeaponCameraTransform;
	FTransform SprintWeaponCameraTransform;
	FTransform SprintCarryCameraTransform;
	FQuat SmoothedSprintRotationCamera=FQuat::Identity;
	FTransform SprintLeftHandGrip;
	FTransform SprintRightHandGrip;
	TMap<FName,FQuat> SprintFingerRotations;
	float ReloadPoseStartTime = -100.0f;
	float ReloadPoseDuration = 0.0f;
	UPROPERTY(Transient)
	TObjectPtr<UAnimMontage> ActiveReloadMontage;
	UPROPERTY(Transient)
	TObjectPtr<UAnimMontage> ActiveSprintMontage;

	UPROPERTY(EditAnywhere, Category ="Destruction", meta = (ClampMin = 0, ClampMax = 10, Units = "s"))
	float RespawnTime = 5.0f;

	FTimerHandle RespawnTimer;

public:

	/** Bullet count updated delegate */
	FBulletCountUpdatedDelegate OnBulletCountUpdated;

	/** Damaged delegate */
	FDamagedDelegate OnDamaged;

public:

	/** Constructor */
	AShooterCharacter();
	virtual void Tick(float DeltaSeconds) override;
	void UpdateViewmodel(float DeltaSeconds);
	void UpdateArmsPresentation(float DeltaSeconds);
	UFUNCTION(BlueprintPure, Category="Weapon")
	UPoseableMeshComponent* GetArmsPresentation() const { return ArmsPresentation; }
	UFUNCTION(BlueprintPure,Category="Transport") UFGHoverBikeComponent* GetHoverBike() const { return HoverBike; }
	UFUNCTION(BlueprintCallable,Category="Transport") void DoToggleHoverBike();
	bool IsHoverBikeMounted() const;
	void HandleHoverBikePresentation(bool Mounted);

protected:

	/** Gameplay initialization */
	virtual void BeginPlay() override;

	/** Gameplay cleanup */
	virtual void EndPlay(EEndPlayReason::Type EndPlayReason) override;

	/** Set up input action bindings */
	virtual void SetupPlayerInputComponent(UInputComponent* InputComponent) override;

public:

	/** Handle incoming damage */
	virtual float TakeDamage(float Damage, struct FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;

public:

	/** Handles aim inputs from either controls or UI interfaces */
	virtual void DoAim(float Yaw, float Pitch) override;

	/** Handles move inputs from either controls or UI interfaces */
	virtual void DoMove(float Right, float Forward)  override;

	/** Handles jump start inputs from either controls or UI interfaces */
	virtual void DoJumpStart()  override;

	/** Handles jump end inputs from either controls or UI interfaces */
	virtual void DoJumpEnd()  override;

	/** Handles start firing input */
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoStartFiring();

	/** Handles stop firing input */
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoStopFiring();

	/** Handles switch weapon input */
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoSwitchWeapon();

	UFUNCTION(BlueprintCallable, Category="Input")
	void DoReload();
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoStartAiming();
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoStopAiming();
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoStartSprinting();
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoStopSprinting();
	UFUNCTION(BlueprintCallable, Category="Input")
	void DoEquipWeaponSlot(int32 SlotIndex);
	UFUNCTION(BlueprintCallable,Category="Input") void SelectFirstWeapon() { DoEquipWeaponSlot(0); }
	UFUNCTION(BlueprintCallable,Category="Input") void SelectSecondWeapon() { DoEquipWeaponSlot(1); }
	UFUNCTION(BlueprintCallable,Category="Input") void SelectThirdWeapon() { DoEquipWeaponSlot(2); }
	UFUNCTION(BlueprintPure, Category="Weapon")
	int32 GetWeaponCount() const { return OwnedWeapons.Num(); }
	UFUNCTION(BlueprintPure, Category="Weapon")
	int32 GetEquippedWeaponSlot() const { return OwnedWeapons.Find(CurrentWeapon); }

	UFUNCTION(BlueprintPure, Category="Weapon")
	AShooterWeapon* GetCurrentWeapon() const { return CurrentWeapon; }
	bool IsAimingDownSights() const { return bAimHeld && CurrentWeapon && AimBlend > 0.5f; }
	float GetAimBlend() const { return AimBlend; }
	float GetShotBloom() const { return ShotBloom; }
	float GetHitFeedbackRemaining() const { return HitFeedbackRemaining; }
	UFUNCTION(BlueprintPure, Category="Weapon")
	float GetLastConfirmedDamage() const { return LastConfirmedDamage; }
	bool WasLastHitKill() const { return bLastHitKilled; }
	UFUNCTION(BlueprintPure, Category="Weapon")
	bool WasLastHitHeadshot() const { return bLastHitHeadshot; }
	UFUNCTION(BlueprintPure, Category="Weapon")
	bool IsSwitchingWeapons() const { return bSwitchingWeapons; }
	void ConfirmWeaponHit(float Damage, bool bKilled, const FVector& HitLocation, bool bHeadshot = false);
	void PlayReloadAnimation(UAnimSequenceBase* Animation, float Duration);
	bool PrepareReload(AShooterWeapon* Weapon);
	void StopReloadAnimation();
	void UpdateSprintAnimation(bool bSprinting);
	void StopSprintAnimation();
	UFUNCTION(BlueprintPure, Category="Weapon")
	bool IsSprinting() const { return IsLocallyControlled() ? (bSprintPresentationActive || (bSprintSwitchCarry && bSprintHeld)) : MotionState.bSprinting; }
	UFUNCTION(BlueprintPure,Category="Weapon|Presentation") FFGShooterMotionState GetMotionState() const;
	UFUNCTION(BlueprintPure,Category="Weapon|Presentation") UPoseableMeshComponent* GetThirdPersonPresentation() const;
	void NotifyAuthoritativeShot();
	UFUNCTION(BlueprintPure, Category="Health") float GetCurrentHealth() const { return CurrentHP; }
	UFUNCTION(BlueprintPure, Category="Health") float GetMaxHealth() const { return MaxHP; }
	bool CaptureRegionState(FFGRegionTravelState& Out) const;
	bool RestoreRegionState(const FFGRegionTravelState& State);
	UFUNCTION(BlueprintPure, Category="Health") int32 GetHealthDamageEvents() const { return HealthDamageEvents; }
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	virtual bool IsNetRelevantFor(const AActor* RealViewer,const AActor* ViewTarget,const FVector& SrcLocation) const override;

public:

	//~Begin IShooterWeaponHolder interface

	/** Attaches a weapon's meshes to the owner */
	virtual void AttachWeaponMeshes(AShooterWeapon* Weapon) override;

	/** Plays the firing montage for the weapon */
	virtual void PlayFiringMontage(UAnimMontage* Montage) override;

	/** Applies weapon recoil to the owner */
	virtual void AddWeaponRecoil(float Recoil) override;

	/** Updates the weapon's HUD with the current ammo count */
	virtual void UpdateWeaponHUD(int32 CurrentAmmo, int32 MagazineSize) override;

	/** Calculates and returns the aim location for the weapon */
	virtual FVector GetWeaponTargetLocation() override;

	/** Gives a weapon of this class to the owner */
	virtual void AddWeaponClass(const TSubclassOf<AShooterWeapon>& WeaponClass) override;

	/** Activates the passed weapon */
	virtual void OnWeaponActivated(AShooterWeapon* Weapon) override;

	/** Deactivates the passed weapon */
	virtual void OnWeaponDeactivated(AShooterWeapon* Weapon) override;

	/** Notifies the owner that the weapon cooldown has expired and it's ready to shoot again */
	virtual void OnSemiWeaponRefire() override;

	//~End IShooterWeaponHolder interface

protected:

	/** Returns true if the character already owns a weapon of the given class */
	AShooterWeapon* FindWeaponOfType(TSubclassOf<AShooterWeapon> WeaponClass) const;

	/** Called when this character's HP is depleted */
	void Die();

	/** Called to allow Blueprint code to react to this character's death */
	UFUNCTION(BlueprintImplementableEvent, Category="Shooter", meta = (DisplayName = "On Death"))
	void BP_OnDeath();

	/** Called from the respawn timer to destroy this character and force the PC to respawn */
	void OnRespawn();

public:

	/** Returns true if the character is dead */
	bool IsDead() const;

	/** Sets the team ID for this character */
	void SetTeam(uint8 Team);
};
