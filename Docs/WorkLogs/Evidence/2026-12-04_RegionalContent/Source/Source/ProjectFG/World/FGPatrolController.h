#pragma once

#include "CoreMinimal.h"
#include "AIController.h"
#include "FGPatrolController.generated.h"

class AShooterNPC;

/** Local patrol, visible-target acquisition, short bursts and a camp leash. */
UCLASS()
class PROJECTFG_API AFGPatrolController : public AAIController
{
	GENERATED_BODY()
public:
	AFGPatrolController();
	virtual void Tick(float DeltaSeconds) override;
	UPROPERTY(Transient, BlueprintReadOnly, Category="Patrol") TObjectPtr<APawn> CombatTarget;
	UPROPERTY(Transient, BlueprintReadOnly, Category="Patrol") FVector HomeLocation;
	UPROPERTY(Transient, BlueprintReadOnly, Category="Patrol") bool bBurstActive=false;
protected:
	virtual void OnPossess(APawn* InPawn) override;
	virtual void OnUnPossess() override;
private:
	UFUNCTION() void OnNPCDied();
	bool CanEngage(const APawn* Player,float Range) const;
	void StopBurst();
	float NextDecisionTime=0;
	float BurstEndTime=0;
	float NextBurstTime=0;
	float AlertUntil=0;
	float LastHP=100;
};
