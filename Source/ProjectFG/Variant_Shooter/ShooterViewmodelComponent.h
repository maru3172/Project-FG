#pragma once

#include "CoreMinimal.h"
#include "Components/ActorComponent.h"
#include "ShooterViewmodelComponent.generated.h"

/** Adjusts the complete hands/weapon assembly after skeletal animation has evaluated. */
UCLASS()
class PROJECTFG_API UShooterViewmodelComponent : public UActorComponent
{
	GENERATED_BODY()
public:
	UShooterViewmodelComponent();
	virtual void TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction) override;
};
