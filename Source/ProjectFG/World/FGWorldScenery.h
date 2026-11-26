#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "FGWorldScenery.generated.h"

/** Batched blockout foliage. Terrain collision is separate from these visuals. */
UCLASS()
class PROJECTFG_API AFGWorldScenery : public AActor
{
	GENERATED_BODY()
public:
	AFGWorldScenery();
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<class UHierarchicalInstancedStaticMeshComponent> Instances;
};
