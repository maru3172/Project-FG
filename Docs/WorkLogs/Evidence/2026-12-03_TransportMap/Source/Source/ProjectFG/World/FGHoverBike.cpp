#include "World/FGHoverBike.h"
#include "World/FGHoverBikeComponent.h"
#include "ShooterCharacter.h"
#include "Camera/CameraComponent.h"
#include "GameFramework/SpringArmComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "UObject/ConstructorHelpers.h"
#include "Materials/MaterialInterface.h"

AFGHoverBike::AFGHoverBike()
{
	PrimaryActorTick.bCanEverTick=true;
	bReplicates=false; // Every replicated mount state creates one local presentation.
	RootComponent=CreateDefaultSubobject<USceneComponent>(TEXT("Bike attachment"));
	Frame=CreateDefaultSubobject<USceneComponent>(TEXT("Hover frame"));Frame->SetupAttachment(RootComponent);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube.Cube"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cylinder(TEXT("/Engine/BasicShapes/Cylinder.Cylinder"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> Body(TEXT("/Game/World/Transport/Materials/M_HoverBikeBody.M_HoverBikeBody"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> Trim(TEXT("/Game/World/Transport/Materials/M_HoverBikeTrim.M_HoverBikeTrim"));
	static ConstructorHelpers::FObjectFinder<UMaterialInterface> Glow(TEXT("/Game/World/Transport/Materials/M_HoverBikeGlow.M_HoverBikeGlow"));
	auto Part=[&](const TCHAR* Name,UStaticMesh* Mesh,FVector Position,FVector Size,UMaterialInterface* Material,FRotator Rotation=FRotator::ZeroRotator)
	{
		UStaticMeshComponent* C=CreateDefaultSubobject<UStaticMeshComponent>(Name);C->SetupAttachment(Frame);C->SetStaticMesh(Mesh);
		C->SetRelativeLocationAndRotation(Position,Rotation);C->SetRelativeScale3D(Size/100);C->SetCollisionEnabled(ECollisionEnabled::NoCollision);C->SetCanEverAffectNavigation(false);
		if (Material) { C->SetMaterial(0,Material); } return C;
	};
	Part(TEXT("Chassis"),Cube.Object,{0,0,-48},{150,48,22},Body.Object);
	Part(TEXT("Nose"),Cube.Object,{53,0,-44},{48,43,17},Body.Object,FRotator(-12,0,0));
	Part(TEXT("Seat"),Cube.Object,{-27,0,-30},{62,40,12},Trim.Object);
	Part(TEXT("Handlebar stem"),Cube.Object,{38,0,-16},{10,10,42},Trim.Object,FRotator(-14,0,0));
	Part(TEXT("Handlebar"),Cube.Object,{46,0,1},{9,78,8},Trim.Object);
	for (int32 Side=-1;Side<=1;Side+=2)
	{
		Part(Side<0 ? TEXT("Left hover rail") : TEXT("Right hover rail"),Cube.Object,{0,Side*43.0,-57},{145,15,16},Body.Object);
		Part(Side<0 ? TEXT("Left foot peg") : TEXT("Right foot peg"),Cube.Object,{0,Side*31.0,-69},{40,18,7},Trim.Object);
		Part(Side<0 ? TEXT("Left thruster") : TEXT("Right thruster"),Cylinder.Object,{-51,Side*43.0,-43},{30,30,51},Trim.Object,FRotator(90,0,0));
		ThrusterLights.Add(Part(Side<0 ? TEXT("Left exhaust") : TEXT("Right exhaust"),Cylinder.Object,{-79,Side*43.0,-43},{22,22,5},Glow.Object,FRotator(90,0,0)));
	}
	RiderMesh=CreateDefaultSubobject<UPoseableMeshComponent>(TEXT("Seated rider"));RiderMesh->SetupAttachment(Frame);
	RiderMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);RiderMesh->SetCanEverAffectNavigation(false);
	RiderMesh->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::None);RiderMesh->SetOwnerNoSee(false);
	CameraBoom=CreateDefaultSubobject<USpringArmComponent>(TEXT("Stable ride camera"));CameraBoom->SetupAttachment(RootComponent);
	CameraBoom->SetUsingAbsoluteRotation(true);CameraBoom->TargetArmLength=390;CameraBoom->TargetOffset={0,0,68};
	CameraBoom->bDoCollisionTest=true;CameraBoom->bEnableCameraLag=true;CameraBoom->CameraLagSpeed=14;CameraBoom->CameraLagMaxDistance=65;
	RideCamera=CreateDefaultSubobject<UCameraComponent>(TEXT("Ride camera"));RideCamera->SetupAttachment(CameraBoom,USpringArmComponent::SocketName);
	RideCamera->FieldOfView=90;RideCamera->PostProcessSettings.bOverride_MotionBlurAmount=true;RideCamera->PostProcessSettings.MotionBlurAmount=0;
}

void AFGHoverBike::InitializeRider(AShooterCharacter* Character)
{
	Rider=Character;
	bExiting=false;MountTime=GetWorld()->GetTimeSeconds();
	AttachToActor(Character,FAttachmentTransformRules::SnapToTargetNotIncludingScale);
	SetActorRelativeTransform(FTransform::Identity);
	AddTickPrerequisiteActor(Character);
	USkeletalMeshComponent* Source=Character->GetMesh();
	RiderMesh->SetSkinnedAssetAndUpdate(Source->GetSkeletalMeshAsset());
	for (int32 I=0;I<Source->GetNumMaterials();++I) { RiderMesh->SetMaterial(I,Source->GetMaterial(I)); }
	RiderMesh->SetRelativeRotation(Source->GetRelativeRotation());
	RiderMesh->SetRelativeScale3D(Source->GetRelativeScale3D());
	RiderMesh->CopyPoseFromSkeletalComponent(Source);
	RiderMesh->RefreshBoneTransforms();
	PoseRider();
	RiderMesh->SetVisibility(!Character->IsLocallyControlled());
	if (AController* Controller=Character->GetController()) { CameraBoom->SetWorldRotation(Controller->GetControlRotation()); }
}
void AFGHoverBike::BeginDismount() { bExiting=true;RiderMesh->SetVisibility(false); }

void AFGHoverBike::PlaceLimb(FName Start,FName Middle,FName End,const FVector& Target,const FVector& Pole)
{
	if (RiderMesh->GetBoneIndex(Start)==INDEX_NONE || RiderMesh->GetBoneIndex(Middle)==INDEX_NONE || RiderMesh->GetBoneIndex(End)==INDEX_NONE) { return; }
	const FVector A=RiderMesh->GetBoneLocationByName(Start,EBoneSpaces::WorldSpace),B=RiderMesh->GetBoneLocationByName(Middle,EBoneSpaces::WorldSpace),C=RiderMesh->GetBoneLocationByName(End,EBoneSpaces::WorldSpace);
	const FQuat StartRotation=RiderMesh->GetBoneRotationByName(Start,EBoneSpaces::WorldSpace).Quaternion(),MiddleRotation=RiderMesh->GetBoneRotationByName(Middle,EBoneSpaces::WorldSpace).Quaternion();
	const float L1=FVector::Distance(A,B),L2=FVector::Distance(B,C);if (L1<1 || L2<1) { return; }
	const FVector D=(Target-A).GetSafeNormal();const float Distance=FMath::Clamp(FVector::Distance(A,Target),FMath::Abs(L1-L2)+.1f,L1+L2-.1f);
	const float Along=(L1*L1-L2*L2+Distance*Distance)/(2*Distance),Height=FMath::Sqrt(FMath::Max(0.0f,L1*L1-Along*Along));
	const FVector P=(Pole-D*FVector::DotProduct(Pole,D)).GetSafeNormal(),NewMiddle=A+D*Along+P*Height,NewEnd=A+D*Distance;
	RiderMesh->SetBoneRotationByName(Start,(FQuat::FindBetweenNormals((B-A).GetSafeNormal(),(NewMiddle-A).GetSafeNormal())*StartRotation).Rotator(),EBoneSpaces::WorldSpace);
	RiderMesh->RefreshBoneTransforms();
	RiderMesh->SetBoneLocationByName(Middle,NewMiddle,EBoneSpaces::WorldSpace);
	RiderMesh->RefreshBoneTransforms();
	RiderMesh->SetBoneRotationByName(Middle,(FQuat::FindBetweenNormals((C-B).GetSafeNormal(),(NewEnd-NewMiddle).GetSafeNormal())*MiddleRotation).Rotator(),EBoneSpaces::WorldSpace);
	RiderMesh->RefreshBoneTransforms();
	RiderMesh->SetBoneLocationByName(End,NewEnd,EBoneSpaces::WorldSpace);
	RiderMesh->RefreshBoneTransforms();
}

void AFGHoverBike::PoseRider()
{
	if (RiderMesh->GetBoneIndex(TEXT("pelvis"))==INDEX_NONE) { RiderMesh->SetVisibility(false);return; }
	const FTransform Bike=GetActorTransform();
	RiderMesh->AddWorldOffset(Bike.TransformPosition({-25,0,-19})-RiderMesh->GetBoneLocationByName(TEXT("pelvis"),EBoneSpaces::WorldSpace));
	if (RiderMesh->GetBoneIndex(TEXT("spine_01"))!=INDEX_NONE)
	{
		const FQuat Old=RiderMesh->GetBoneRotationByName(TEXT("spine_01"),EBoneSpaces::WorldSpace).Quaternion();
		RiderMesh->SetBoneRotationByName(TEXT("spine_01"),(FQuat(GetActorRightVector(),FMath::DegreesToRadians(19.0f))*Old).Rotator(),EBoneSpaces::WorldSpace);
		RiderMesh->RefreshBoneTransforms();
	}
	for (int32 Side=-1;Side<=1;Side+=2)
	{
		const bool Left=Side<0;
		PlaceLimb(Left ? TEXT("thigh_l") : TEXT("thigh_r"),Left ? TEXT("calf_l") : TEXT("calf_r"),Left ? TEXT("foot_l") : TEXT("foot_r"),Bike.TransformPosition({4,Side*31.0,-64}),GetActorForwardVector());
		PlaceLimb(Left ? TEXT("upperarm_l") : TEXT("upperarm_r"),Left ? TEXT("lowerarm_l") : TEXT("lowerarm_r"),Left ? TEXT("hand_l") : TEXT("hand_r"),Bike.TransformPosition({46,Side*34.0,5}),GetActorRightVector()*Side-GetActorUpVector()*.5f);
	}
}

void AFGHoverBike::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);if (!IsValid(Rider)) { Destroy();return; }
	RiderMesh->SetVisibility(!bExiting && (!Rider->IsLocallyControlled() || GetWorld()->GetTimeSeconds()-MountTime>.18f));
	const float Speed=Rider->GetVelocity().Size2D();
	const float Bank=FMath::Clamp(static_cast<float>(FVector::DotProduct(Rider->GetVelocity(),Rider->GetActorRightVector())/180),-7.0f,7.0f);
	const FVector Normal=Rider->GetCharacterMovement()->CurrentFloor.HitResult.ImpactNormal;
	const float Pitch=FMath::Clamp(static_cast<float>(FMath::RadiansToDegrees(FMath::Atan2(-FVector::DotProduct(Normal,Rider->GetActorForwardVector()),FMath::Max(.1,Normal.Z)))),-10.0f,10.0f);
	const FRotator Desired(Pitch,0,Bank);Frame->SetRelativeRotation(FMath::RInterpTo(Frame->GetRelativeRotation(),Desired,DeltaSeconds,5));
	Frame->SetRelativeLocation({0,0,FMath::Sin(GetWorld()->GetTimeSeconds()*3.2f)*1.0f});
	for (UStaticMeshComponent* Light:ThrusterLights) { Light->SetRelativeScale3D(FVector(.22,.22,.05+FMath::Clamp(Speed/3000,0.0f,1.0f)*.06)); }
	if (Rider->IsLocallyControlled() && Rider->GetController())
	{
		FRotator R=Rider->GetController()->GetControlRotation();R.Roll=0;R.Pitch=FMath::ClampAngle(R.Pitch,-55.0,20.0);CameraBoom->SetWorldRotation(R);
	}
}
