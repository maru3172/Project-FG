#pragma once

#include "CoreMinimal.h"
#include "NavMesh/NavMeshBoundsVolume.h"
#include "FGPatrolCamp.generated.h"

class AShooterNPC;
class APawn;
class UBoxComponent;

/** Ordinary world enemies. Also bounds their local, baked navigation area. */
UCLASS()
class PROJECTFG_API AFGPatrolCamp : public ANavMeshBoundsVolume
{
	GENERATED_BODY()
public:
	AFGPatrolCamp();
	virtual void Tick(float DeltaSeconds) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	UPROPERTY(VisibleAnywhere, BlueprintReadOnly) TObjectPtr<UBoxComponent> PatrolBounds;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Patrol") int32 ZoneIndex=0;
	UPROPERTY(Transient,BlueprintReadOnly,Category="World|Phase") int32 PhaseIndex=0;
	void InitializePhaseCopy(int32 Phase);
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Patrol") TSubclassOf<AShooterNPC> NPCClass;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Patrol", meta=(ClampMin="1",ClampMax="6")) int32 GroupSize=3;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Patrol") float ActivationRadius=18000;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Patrol") float DespawnRadius=26000;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Patrol") float RespawnSeconds=45;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Boss") bool bBossEncounter=false;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Boss") FText BossName;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="Boss", meta=(ClampMin="1")) float BossHealth=900;
	UPROPERTY(Transient, BlueprintReadOnly, Category="Patrol") TArray<TObjectPtr<AShooterNPC>> ActiveNPCs;
	UPROPERTY(Transient, BlueprintReadOnly, Category="Patrol") int32 SpawnGeneration=0;
	UPROPERTY(Transient, BlueprintReadOnly, Category="Patrol") float NextSpawnTime=0;
	UFUNCTION(BlueprintCallable, CallInEditor, Category="Patrol") void BuildPatrolNavigation();
	UFUNCTION(BlueprintPure, Category="Patrol") bool HasPatrolNavigation() const;
	static bool IsArrivalSafe(const APawn* Player);
private:
	void SpawnGroup();
	void RetireGroup();
	bool bHadLivingGroup=false;
};
