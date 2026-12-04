#pragma once
#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "Engine/EngineTypes.h"
#include "FGHoverBikeComponent.generated.h"
class AShooterCharacter;
class AFGHoverBike;

/** Mount state uses the existing CharacterMovement, health and phase identity. */
UCLASS(ClassGroup=(Transport),meta=(BlueprintSpawnableComponent))
class PROJECTFG_API UFGHoverBikeComponent : public UActorComponent
{
	GENERATED_BODY()
public:
	UFGHoverBikeComponent();
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void TickComponent(float DeltaSeconds,ELevelTick TickType,FActorComponentTickFunction* ThisTickFunction) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
	UFUNCTION(BlueprintCallable) void ToggleMount();
	UFUNCTION(BlueprintCallable) void SetBoostHeld(bool Held);
	UFUNCTION(BlueprintCallable) void ForceDismount();
	UFUNCTION(BlueprintPure) bool IsMounted() const { return bMounted; }
	UFUNCTION(BlueprintPure) bool IsBoosting() const { return bMounted && bBoostHeld; }
	UFUNCTION(BlueprintPure) AFGHoverBike* GetBikePresentation() const { return Bike; }
	UFUNCTION(BlueprintPure) FText GetStatusText() const;
private:
	UPROPERTY(ReplicatedUsing=OnRep_Mounted) bool bMounted=false;
	UPROPERTY(Replicated) bool bBoostHeld=false;
	UPROPERTY(Transient) TObjectPtr<AFGHoverBike> Bike;
	UPROPERTY(Transient) TObjectPtr<AShooterCharacter> Rider;
	bool bApplied=false,bWasControllerYaw=true,bWasOrientToMovement=false,bWasSeparateBraking=false;
	float OriginalRadius=34,OriginalHalfHeight=96,OriginalSpeed=600,OriginalAcceleration=2048,OriginalFriction=8,OriginalBraking=2048,OriginalBrakingFriction=0,OriginalBrakingFactor=2;
	FRotator OriginalRotationRate;
	TEnumAsByte<ECollisionResponse> OriginalCameraResponse=ECR_Block;
	TEnumAsByte<ECollisionResponse> OriginalMeshCameraResponse=ECR_Block;
	FText FailureText;
	float FailureUntil=-1;
	UFUNCTION() void OnRep_Mounted();
	UFUNCTION(Server,Reliable) void ServerToggleMount();
	UFUNCTION(Server,Reliable) void ServerSetBoost(bool Held);
	UFUNCTION(Server,Reliable) void ServerDismount();
	bool CanMount(FVector& Position) const;
	void ApplyMounted();
	void ApplyDismounted();
};
