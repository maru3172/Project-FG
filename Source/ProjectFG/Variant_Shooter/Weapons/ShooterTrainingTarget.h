#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ShooterTrainingTarget.generated.h"

class UStaticMeshComponent;
class UMaterialInstanceDynamic;
class UPrimitiveComponent;

/** Resetting reactive plate for tuning shot feel without AI interruptions. */
UCLASS()
class PROJECTFG_API AShooterTrainingTarget : public AActor
{
	GENERATED_BODY()
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UStaticMeshComponent> Plate;
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UStaticMeshComponent> HeadPlate;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> PlateMaterial;
	UPROPERTY(Transient)
	TObjectPtr<UMaterialInstanceDynamic> HeadMaterial;
	float Health = 100.0f;
	float ResetRemaining = 0.0f;
	float HitPulse = 0.0f;
	FVector RestScale;
	FRotator RestRotation;
public:
	AShooterTrainingTarget();
	virtual void BeginPlay() override;
	virtual void Tick(float DeltaSeconds) override;
	virtual float TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser) override;
	UFUNCTION(BlueprintPure, Category="Target")
	bool IsDown() const { return ResetRemaining > 0.0f; }
	bool IsHeadComponent(const UPrimitiveComponent* Component) const;
	UFUNCTION(BlueprintPure, Category="Target")
	FVector GetHeadLocation() const;
	UFUNCTION(BlueprintPure, Category="Target")
	float GetRemainingHealth() const { return Health; }
};
