#include "ShooterImpactEffect.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ConstructorHelpers.h"

AShooterImpactEffect::AShooterImpactEffect()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	Sparks = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Sparks"));
	Ring = CreateDefaultSubobject<UInstancedStaticMeshComponent>(TEXT("Impact Ring"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Shape(TEXT("/Engine/BasicShapes/Cube.Cube"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> Material(TEXT("/Game/Variant_Shooter/GunFeel/Materials/M_ImpactGlow.M_ImpactGlow"));
	ImpactMaterial = Material.Object;
	for (UInstancedStaticMeshComponent* Component : {Sparks.Get(),Ring.Get()})
	{
		Component->SetupAttachment(RootComponent);
		Component->SetStaticMesh(Shape.Object);
		Component->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Component->SetGenerateOverlapEvents(false);
		Component->SetCastShadow(false);
		Component->SetCanEverAffectNavigation(false);
		Component->bAffectDistanceFieldLighting = false;
		Component->SetVisibleInRayTracing(false);
	}
	SetActorEnableCollision(false);
}

void AShooterImpactEffect::InitializeImpact(const FVector& Normal, bool bHeadshot, bool bDamageConfirmed)
{
	bCritical = bHeadshot;
	SurfaceNormal = Normal.GetSafeNormal();
	if (SurfaceNormal.IsNearlyZero()) { SurfaceNormal = FVector::UpVector; }
	SurfaceNormal.FindBestAxisVectors(AxisU,AxisV);
	Duration = bCritical ? 0.34f : 0.24f;
	DynamicMaterial = UMaterialInstanceDynamic::Create(ImpactMaterial,this);
	if (DynamicMaterial)
	{
		DynamicMaterial->SetVectorParameterValue(TEXT("ImpactColor"), bCritical ? FLinearColor(2.7f,1.5f,0.35f) : bDamageConfirmed ? FLinearColor(1.2f,1.7f,1.5f) : FLinearColor(1.4f,1.1f,0.7f));
		Sparks->SetMaterial(0,DynamicMaterial);
		Ring->SetMaterial(0,DynamicMaterial);
	}
	FRandomStream Random(FMath::Rand());
	const int32 Count = bCritical ? 24 : 12;
	for (int32 I=0; I<Count; ++I)
	{
		const float Angle = I*TWO_PI/Count + Random.FRandRange(-0.2f,0.2f);
		const float Speed = Random.FRandRange(bCritical ? 150.0f : 90.0f,bCritical ? 260.0f : 170.0f);
		Velocities.Add((AxisU*FMath::Cos(Angle)+AxisV*FMath::Sin(Angle))*Speed+SurfaceNormal*Random.FRandRange(20.0f,75.0f));
		Sparks->AddInstance(FTransform::Identity);
	}
	for (int32 I=0; I<20; ++I) { Ring->AddInstance(FTransform::Identity); }
	UpdateGeometry();
	SetLifeSpan(Duration);
}

void AShooterImpactEffect::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	Age += DeltaSeconds;
	if (Age >= Duration) { Destroy(); return; }
	UpdateGeometry();
}

void AShooterImpactEffect::UpdateGeometry()
{
	const float P = FMath::Clamp(Age/Duration,0.0f,1.0f);
	const float Fade = FMath::Square(1.0f-P);
	if (DynamicMaterial) { DynamicMaterial->SetScalarParameterValue(TEXT("Fade"),Fade); }
	for (int32 I=0; I<Velocities.Num(); ++I)
	{
		const FVector Position = Velocities[I]*Age + FVector(0,0,-55.0f*Age*Age) + SurfaceNormal*1.5f;
		const FVector Scale((bCritical ? 16.0f : 10.0f)*(1.0f-P*0.55f)/100.0f,(bCritical ? 1.7f : 1.2f)/100.0f,(bCritical ? 1.7f : 1.2f)/100.0f);
		Sparks->UpdateInstanceTransform(I,FTransform(Velocities[I].Rotation(),Position,Scale),false,I==Velocities.Num()-1,true);
	}
	const float Radius = FMath::Lerp(3.0f,bCritical ? 36.0f : 16.0f,P);
	for (int32 I=0; I<20; ++I)
	{
		const float A = I*TWO_PI/20.0f;
		const FVector Radial = AxisU*FMath::Cos(A)+AxisV*FMath::Sin(A);
		const FVector Tangent = -AxisU*FMath::Sin(A)+AxisV*FMath::Cos(A);
		Ring->UpdateInstanceTransform(I,FTransform(Tangent.Rotation(),Radial*Radius+SurfaceNormal*2.0f,FVector(Radius*0.0033f,0.007f,0.007f)),false,I==19,true);
	}
}
