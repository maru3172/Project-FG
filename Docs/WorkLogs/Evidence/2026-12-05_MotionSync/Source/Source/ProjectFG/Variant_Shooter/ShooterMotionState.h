#pragma once
#include "CoreMinimal.h"
#include "ShooterMotionState.generated.h"

/** Authoritative action state, not a stream of per-bone transforms. */
USTRUCT(BlueprintType)
struct PROJECTFG_API FFGShooterMotionState
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) bool bInitialized=false;
	UPROPERTY(BlueprintReadOnly) bool bSprinting=false;
	UPROPERTY(BlueprintReadOnly) bool bAiming=false;
	UPROPERTY(BlueprintReadOnly) bool bAirborne=false;
	UPROPERTY(BlueprintReadOnly) bool bFiring=false;
	UPROPERTY(BlueprintReadOnly) bool bReloading=false;
	UPROPERTY(BlueprintReadOnly) bool bSwitching=false;
	UPROPERTY(BlueprintReadOnly) bool bDrawing=false;
	UPROPERTY(BlueprintReadOnly) bool bMounted=false;
	UPROPERTY(BlueprintReadOnly) uint8 WeaponProfile=0;
	UPROPERTY() int16 AimPitchTenths=0;
	UPROPERTY() int16 AimYawTenths=0;
	UPROPERTY() uint16 ShotSequence=0;
	UPROPERTY(BlueprintReadOnly) float LastShotTime=-1000;
	UPROPERTY(BlueprintReadOnly) float GaitStartTime=0;
	UPROPERTY(BlueprintReadOnly) float SwitchStartTime=0;
	UPROPERTY(BlueprintReadOnly) float SwitchDuration=.36f;
	FRotator GetViewRotation() const { return FRotator(AimPitchTenths*.1f,AimYawTenths*.1f,0); }
};
