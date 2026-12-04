#include "ShooterDroppedMagazine.h"
#include "Components/StaticMeshComponent.h"

AShooterDroppedMagazine::AShooterDroppedMagazine()
{
	PrimaryActorTick.bCanEverTick = false;
	RootComponent = Magazine = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Dropped Magazine"));
	Magazine->SetCollisionObjectType(ECC_PhysicsBody);
	Magazine->SetCollisionResponseToAllChannels(ECR_Ignore);
	Magazine->SetCollisionResponseToChannel(ECC_WorldStatic,ECR_Block);
	Magazine->SetCollisionResponseToChannel(ECC_PhysicsBody,ECR_Block);
	Magazine->SetCanEverAffectNavigation(false);
	Magazine->SetLinearDamping(0.8f);
	Magazine->SetAngularDamping(1.5f);
}

void AShooterDroppedMagazine::InitializeMagazine(UStaticMesh* Mesh, UMaterialInterface* Material, const FVector& Velocity)
{
	Magazine->SetStaticMesh(Mesh);
	if (Material) { Magazine->SetMaterial(0,Material); }
	Magazine->SetCollisionEnabled(ECollisionEnabled::QueryAndPhysics);
	Magazine->SetSimulatePhysics(true);
	Magazine->SetMassOverrideInKg(NAME_None,0.25f);
	Magazine->SetPhysicsLinearVelocity(Velocity);
	Magazine->SetPhysicsAngularVelocityInDegrees(FVector(90.0f,140.0f,35.0f));
	SetLifeSpan(8.0f);
}
