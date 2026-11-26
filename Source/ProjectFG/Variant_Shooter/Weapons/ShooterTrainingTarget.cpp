#include "ShooterTrainingTarget.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ConstructorHelpers.h"

AShooterTrainingTarget::AShooterTrainingTarget()
{
	PrimaryActorTick.bCanEverTick = true;
	Plate = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Plate"));
	SetRootComponent(Plate);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Shape(TEXT("/Engine/BasicShapes/Cube.Cube"));
	Plate->SetStaticMesh(Shape.Object);
	Plate->SetCollisionProfileName(TEXT("BlockAll"));
	HeadPlate = CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Head Plate"));
	HeadPlate->SetupAttachment(Plate);
	HeadPlate->SetStaticMesh(Shape.Object);
	HeadPlate->SetCollisionProfileName(TEXT("BlockAll"));
	HeadPlate->SetAbsolute(false,false,true);
	HeadPlate->SetRelativeLocation(FVector(0,0,75));
	HeadPlate->SetRelativeScale3D(FVector(0.12f,0.34f,0.34f));
	SetCanBeDamaged(true);
}

void AShooterTrainingTarget::BeginPlay()
{
	Super::BeginPlay();
	RestScale = GetActorScale3D();
	RestRotation = GetActorRotation();
	PlateMaterial = Plate->CreateDynamicMaterialInstance(0);
	HeadPlate->SetMaterial(0,Plate->GetMaterial(0));
	HeadMaterial = HeadPlate->CreateDynamicMaterialInstance(0);
}

void AShooterTrainingTarget::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	HitPulse = FMath::Max(0.0f, HitPulse - DeltaSeconds * 8.0f);
	if (ResetRemaining > 0.0f)
	{
		ResetRemaining = FMath::Max(0.0f, ResetRemaining - DeltaSeconds);
		SetActorScale3D(RestScale * FVector(1.0f, 1.0f, 0.12f));
		HeadPlate->SetHiddenInGame(true);
		if (ResetRemaining == 0.0f)
		{
			Health = 100.0f;
			SetActorScale3D(RestScale);
			SetActorEnableCollision(true);
			HeadPlate->SetHiddenInGame(false);
		}
	}
	FRotator Rotation = RestRotation;
	Rotation.Pitch += HitPulse * -9.0f;
	SetActorRotation(Rotation);
	if (PlateMaterial)
	{
		PlateMaterial->SetScalarParameterValue(TEXT("HitPulse"), HitPulse * 3.0f);
	}
	if (HeadMaterial) { HeadMaterial->SetScalarParameterValue(TEXT("HitPulse"),HitPulse*3.0f); }
}

float AShooterTrainingTarget::TakeDamage(float Damage, const FDamageEvent& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	if (!HasAuthority() || IsDown() || Damage <= 0.0f) { return 0.0f; }
	const float Applied = FMath::Min(Damage, Health);
	Health -= Applied;
	HitPulse = 1.0f;
	if (Health <= 0.0f)
	{
		ResetRemaining = 1.6f;
		SetActorEnableCollision(false);
	}
	return Applied;
}

bool AShooterTrainingTarget::IsHeadComponent(const UPrimitiveComponent* Component) const { return Component == HeadPlate; }
FVector AShooterTrainingTarget::GetHeadLocation() const { return HeadPlate->GetComponentLocation(); }
