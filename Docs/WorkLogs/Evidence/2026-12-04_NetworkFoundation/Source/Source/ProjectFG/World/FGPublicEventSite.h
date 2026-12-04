#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "FGPublicEventSite.generated.h"

USTRUCT(BlueprintType)
struct FFGEventPhaseProgress
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) int32 PhaseIndex=0;
	UPROPERTY(BlueprintReadOnly) float Progress=0;
};

/** A first public activity: remain near the signal to secure it together.
 * Every population phase advances independently against the public clock.
 */
UCLASS()
class PROJECTFG_API AFGPublicEventSite : public AActor
{
	GENERATED_BODY()
public:
	AFGPublicEventSite();
	UPROPERTY(EditAnywhere, BlueprintReadOnly) int32 ZoneIndex=0;
	UPROPERTY(EditAnywhere) float CaptureRadius=2200;
	UPROPERTY(EditAnywhere) float CaptureSeconds=30;
	UPROPERTY(Replicated) int32 EventSequence=INDEX_NONE;
	UPROPERTY(Replicated, BlueprintReadOnly) TArray<FFGEventPhaseProgress> PhaseProgress;
	UPROPERTY(VisibleAnywhere) TObjectPtr<class UStaticMeshComponent> Signal;
	UPROPERTY(VisibleAnywhere) TObjectPtr<class UPointLightComponent> Light;
	UPROPERTY(VisibleAnywhere) TObjectPtr<class UTextRenderComponent> Label;
	UFUNCTION(BlueprintPure) float GetProgress(int32 PhaseIndex) const;
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
};
