#include "ShooterViewmodelComponent.h"
#include "ShooterCharacter.h"

UShooterViewmodelComponent::UShooterViewmodelComponent()
{
	PrimaryComponentTick.bCanEverTick = true;
	PrimaryComponentTick.TickGroup = TG_PostUpdateWork;
}

void UShooterViewmodelComponent::TickComponent(float DeltaTime, ELevelTick TickType, FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime, TickType, ThisTickFunction);
	if (AShooterCharacter* Character = Cast<AShooterCharacter>(GetOwner())) { Character->UpdateViewmodel(DeltaTime); }
}
