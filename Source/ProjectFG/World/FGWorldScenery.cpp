#include "World/FGWorldScenery.h"
#include "Components/HierarchicalInstancedStaticMeshComponent.h"

AFGWorldScenery::AFGWorldScenery()
{
	Instances=CreateDefaultSubobject<UHierarchicalInstancedStaticMeshComponent>(TEXT("SceneryInstances"));
	SetRootComponent(Instances);
	Instances->SetMobility(EComponentMobility::Static);
	Instances->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Instances->SetCanEverAffectNavigation(false);
	Instances->SetCullDistances(140000,185000);
}
