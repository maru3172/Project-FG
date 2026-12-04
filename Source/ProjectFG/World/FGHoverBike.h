#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "FGHoverBike.generated.h"

class AShooterCharacter;
class UCameraComponent;
class USpringArmComponent;
class USceneComponent;
class UStaticMeshComponent;
class UPoseableMeshComponent;

/** Local presentation attached to the existing player pawn; never a second pawn. */
UCLASS()
class PROJECTFG_API AFGHoverBike : public AActor
{
	GENERATED_BODY()
public:
	AFGHoverBike();
	virtual void Tick(float DeltaSeconds) override;
	void InitializeRider(AShooterCharacter* Character);
	void BeginDismount();
	UFUNCTION(BlueprintPure) UCameraComponent* GetRideCamera() const { return RideCamera; }
	UFUNCTION(BlueprintPure) UPoseableMeshComponent* GetRiderMesh() const { return RiderMesh; }
private:
	UPROPERTY() TObjectPtr<AShooterCharacter> Rider;
	UPROPERTY(VisibleAnywhere) TObjectPtr<USceneComponent> Frame;
	UPROPERTY(VisibleAnywhere) TObjectPtr<USpringArmComponent> CameraBoom;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UCameraComponent> RideCamera;
	UPROPERTY(VisibleAnywhere) TObjectPtr<UPoseableMeshComponent> RiderMesh;
	UPROPERTY() TArray<TObjectPtr<UStaticMeshComponent>> ThrusterLights;
	void PoseRider();
	float MountTime=0;
	bool bExiting=false;
	void PlaceLimb(FName Start,FName Middle,FName End,const FVector& Target,const FVector& Pole);
};
