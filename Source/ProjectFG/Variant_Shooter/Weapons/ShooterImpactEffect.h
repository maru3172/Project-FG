#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ShooterImpactEffect.generated.h"

class UInstancedStaticMeshComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;

/** Short-lived, collision-free spark streaks and a local impact ring. */
UCLASS()
class PROJECTFG_API AShooterImpactEffect : public AActor
{
	GENERATED_BODY()
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UInstancedStaticMeshComponent> Sparks;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UInstancedStaticMeshComponent> Ring;
	UPROPERTY()
	TObjectPtr<UMaterialInterface> ImpactMaterial;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> DynamicMaterial;
	TArray<FVector> Velocities;
	FVector SurfaceNormal = FVector::UpVector;
	FVector AxisU = FVector::ForwardVector;
	FVector AxisV = FVector::RightVector;
	float Age = 0.0f;
	float Duration = 0.24f;
	bool bCritical = false;
	void UpdateGeometry();
public:
	AShooterImpactEffect();
	void InitializeImpact(const FVector& Normal, bool bHeadshot, bool bDamageConfirmed);
	virtual void Tick(float DeltaSeconds) override;
	UFUNCTION(BlueprintPure, Category="Impact")
	bool IsCriticalImpact() const { return bCritical; }
};
