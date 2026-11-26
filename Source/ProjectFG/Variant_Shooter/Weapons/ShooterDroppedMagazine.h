#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "ShooterDroppedMagazine.generated.h"
class UStaticMeshComponent;
class UStaticMesh;
class UMaterialInterface;

/** A spent magazine that settles on the floor and expires after eight seconds. */
UCLASS()
class PROJECTFG_API AShooterDroppedMagazine : public AActor
{
	GENERATED_BODY()
	UPROPERTY(VisibleAnywhere)
	TObjectPtr<UStaticMeshComponent> Magazine;
public:
	AShooterDroppedMagazine();
	void InitializeMagazine(UStaticMesh* Mesh, UMaterialInterface* Material, const FVector& Velocity);
};
