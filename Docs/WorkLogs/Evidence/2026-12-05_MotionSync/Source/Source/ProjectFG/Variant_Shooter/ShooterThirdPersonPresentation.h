#pragma once
#include "CoreMinimal.h"
#include "Components/PoseableMeshComponent.h"
#include "ShooterThirdPersonPresentation.generated.h"

class AShooterCharacter;
/** Retains the existing locomotion/jump/ragdoll pose and solves the carrying arms. */
UCLASS(ClassGroup=(Shooter))
class PROJECTFG_API UShooterThirdPersonPresentation : public UPoseableMeshComponent
{
	GENERATED_BODY()
public:
	UShooterThirdPersonPresentation();
	void ReleaseToDeathMesh();
	virtual void TickComponent(float DeltaTime,ELevelTick TickType,FActorComponentTickFunction* ThisTickFunction) override;
private:
	TWeakObjectPtr<USkinnedAsset> CopiedAsset;
	float SprintWeight=0;
	float AimWeight=0;
	float GroundWeight=1;
	float AirOffset=0;
	bool bWeightsReady=false;
	bool bHandReady=false;
	FTransform SmoothedRightActor=FTransform::Identity;
	uint8 LastProfile=255;
	float ProfileBlend=1;
	TArray<FTransform> LastRawPose;
	TArray<FTransform> BlendFromPose;
	void UpdatePresentation(AShooterCharacter* Player,float DeltaTime);
	void BuildComponentPose(TArray<FTransform>& Out) const;
	FTransform SolveArm(const TArray<FTransform>& Base,bool bLeft,const FTransform& Target,const FVector& Pole);
};
