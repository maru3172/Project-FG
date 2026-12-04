#include "ShooterThirdPersonPresentation.h"
#include "ShooterCharacter.h"
#include "ShooterWeapon.h"
#include "ShooterMotionState.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/CharacterMovementComponent.h"

UShooterThirdPersonPresentation::UShooterThirdPersonPresentation()
{
	PrimaryComponentTick.bCanEverTick=true;PrimaryComponentTick.bStartWithTickEnabled=true;
	PrimaryComponentTick.TickGroup=TG_PostUpdateWork;
	SetCollisionEnabled(ECollisionEnabled::NoCollision);SetCanEverAffectNavigation(false);
	SetReceivesDecals(false);
	SetOwnerNoSee(true);SetCastShadow(true);SetBoundsScale(1.3f);
	SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::WorldSpaceRepresentation);
}

void UShooterThirdPersonPresentation::ReleaseToDeathMesh()
{
	if (AShooterCharacter* Player=Cast<AShooterCharacter>(GetOwner()))
	{
		if (USkeletalMeshComponent* Source=Player->GetMesh()) { Source->SetVisibility(true,false);Source->SetCastShadow(true);Source->GlobalAnimRateScale=1; }
	}
	SetVisibility(false,false);SetComponentTickEnabled(false);
}

void UShooterThirdPersonPresentation::TickComponent(float DeltaTime,ELevelTick TickType,FActorComponentTickFunction* ThisTickFunction)
{
	Super::TickComponent(DeltaTime,TickType,ThisTickFunction);
	if (AShooterCharacter* Player=Cast<AShooterCharacter>(GetOwner())) { UpdatePresentation(Player,FMath::Clamp(DeltaTime,0.0f,.1f)); }
}

void UShooterThirdPersonPresentation::BuildComponentPose(TArray<FTransform>& Out) const
{
	const USkeletalMesh* Mesh=Cast<USkeletalMesh>(GetSkinnedAsset());if (!Mesh) { return; }
	const FReferenceSkeleton& Ref=Mesh->GetRefSkeleton();const int32 Count=FMath::Min(Ref.GetNum(),BoneSpaceTransforms.Num());
	Out.SetNum(Count);
	for (int32 I=0;I<Count;++I)
	{
		const int32 Parent=Ref.GetParentIndex(I);Out[I]=Parent!=INDEX_NONE ? BoneSpaceTransforms[I]*Out[Parent] : BoneSpaceTransforms[I];
	}
}

FTransform UShooterThirdPersonPresentation::SolveArm(const TArray<FTransform>& Base,bool bLeft,const FTransform& Target,const FVector& Pole)
{
	const FName UpperName=bLeft ? TEXT("upperarm_l") : TEXT("upperarm_r");
	const FName LowerName=bLeft ? TEXT("lowerarm_l") : TEXT("lowerarm_r");
	const FName HandName=bLeft ? TEXT("hand_l") : TEXT("hand_r");
	const int32 Upper=GetBoneIndex(UpperName),Lower=GetBoneIndex(LowerName),Hand=GetBoneIndex(HandName);
	const USkeletalMesh* Mesh=Cast<USkeletalMesh>(GetSkinnedAsset());
	if (!Mesh || !Base.IsValidIndex(Upper) || !Base.IsValidIndex(Lower) || !Base.IsValidIndex(Hand)) { return Target; }
	const int32 Parent=Mesh->GetRefSkeleton().GetParentIndex(Upper);if (!Base.IsValidIndex(Parent)) { return Target; }
	const FVector Shoulder=Base[Upper].GetLocation(),Elbow=Base[Lower].GetLocation(),Wrist=Base[Hand].GetLocation();
	const float UpperLength=FVector::Distance(Shoulder,Elbow),LowerLength=FVector::Distance(Elbow,Wrist);
	if (UpperLength<1 || LowerLength<1) { return Target; }
	FVector Direction=(Target.GetLocation()-Shoulder).GetSafeNormal();
	if (Direction.IsNearlyZero()) { Direction=(Wrist-Shoulder).GetSafeNormal(); }
	const float Distance=FMath::Clamp(FVector::Distance(Target.GetLocation(),Shoulder),FMath::Abs(UpperLength-LowerLength)+.5f,UpperLength+LowerLength-.5f);
	const FVector NewWrist=Shoulder+Direction*Distance;
	FVector Bend=Pole-Shoulder;Bend=(Bend-Direction*FVector::DotProduct(Bend,Direction)).GetSafeNormal();
	if (Bend.IsNearlyZero()) { Bend=FVector::CrossProduct(Direction,FVector::UpVector).GetSafeNormal(); }
	const float Along=(UpperLength*UpperLength-LowerLength*LowerLength+Distance*Distance)/(2*Distance);
	const float Height=FMath::Sqrt(FMath::Max(0.0f,UpperLength*UpperLength-Along*Along));
	const FVector NewElbow=Shoulder+Direction*Along+Bend*Height;
	FTransform NewUpper=Base[Upper],NewLower=Base[Lower],NewHand=Target;
	NewUpper.SetRotation((FQuat::FindBetweenNormals((Elbow-Shoulder).GetSafeNormal(),(NewElbow-Shoulder).GetSafeNormal())*Base[Upper].GetRotation()).GetNormalized());
	NewLower.SetLocation(NewElbow);
	NewLower.SetRotation((FQuat::FindBetweenNormals((Wrist-Elbow).GetSafeNormal(),(NewWrist-NewElbow).GetSafeNormal())*Base[Lower].GetRotation()).GetNormalized());
	NewHand.SetLocation(NewWrist);
	BoneSpaceTransforms[Upper]=NewUpper.GetRelativeTransform(Base[Parent]);
	BoneSpaceTransforms[Lower]=NewLower.GetRelativeTransform(NewUpper);
	BoneSpaceTransforms[Hand]=NewHand.GetRelativeTransform(NewLower);
	return NewHand;
}

void UShooterThirdPersonPresentation::UpdatePresentation(AShooterCharacter* Player,float Dt)
{
	USkeletalMeshComponent* Source=Player->GetMesh();if (!Source || !Source->GetSkinnedAsset()) { return; }
	if (CopiedAsset.Get()!=Source->GetSkinnedAsset())
	{
		SetSkinnedAssetAndUpdate(Source->GetSkinnedAsset());CopiedAsset=Source->GetSkinnedAsset();
		bWeightsReady=false;bHandReady=false;LastProfile=255;LastRawPose.Reset();BlendFromPose.Reset();
		for (int32 I=0;I<Source->GetNumMaterials();++I) { SetMaterial(I,Source->GetMaterial(I)); }
	}
	// Keep the original mesh as the animation/collision source. Physics deaths
	// use its original ragdoll directly instead of copying pre-physics locals.
	Source->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
	if (Player->IsDead())
	{
		SetVisibility(false,false);return;
	}
	Source->SetVisibility(false,false);Source->SetCastShadow(false);
	const FFGShooterMotionState State=Player->GetMotionState();
	Source->GlobalAnimRateScale=FMath::FInterpTo(Source->GlobalAnimRateScale,State.bSprinting && !State.bAirborne ? 1.35f : 1.0f,Dt,8);
	if (State.bMounted) { SetVisibility(false,false);return; }
	SetVisibility(true,false);SetOwnerNoSee(Source->bOwnerNoSee);
	SetWorldTransform(Source->GetComponentTransform());CopyPoseFromSkeletalComponent(Source);
	if (!bWeightsReady && State.bInitialized)
	{
		SprintWeight=State.bSprinting ? 1 : 0;AimWeight=State.bAiming ? 1 : 0;GroundWeight=State.bAirborne ? 0 : 1;bWeightsReady=true;
	}
	AShooterWeapon* Weapon=Player->GetCurrentWeapon();if (!Weapon || !Weapon->GetThirdPersonMesh()) { RefreshBoneTransforms();return; }
	const uint8 Profile=static_cast<uint8>(Weapon->GetWeaponProfile());
	if (LastProfile!=Profile)
	{
		BlendFromPose=LastRawPose;ProfileBlend=BlendFromPose.Num()==BoneSpaceTransforms.Num() ? 0.0f : 1.0f;LastProfile=Profile;
	}
	LastRawPose=BoneSpaceTransforms;
	if (ProfileBlend<1)
	{
		ProfileBlend=FMath::Min(1.0f,ProfileBlend+Dt/.16f);const float Weight=FMath::SmoothStep(0.0f,1.0f,ProfileBlend);
		for (int32 I=0;I<BoneSpaceTransforms.Num();++I) { BoneSpaceTransforms[I].Blend(BlendFromPose[I],LastRawPose[I],Weight); }
	}
	TArray<FTransform> Base;BuildComponentPose(Base);
	const int32 RightIndex=GetBoneIndex(TEXT("hand_r")),LeftIndex=GetBoneIndex(TEXT("hand_l"));
	if (!Base.IsValidIndex(RightIndex) || !Base.IsValidIndex(LeftIndex)) { RefreshBoneTransforms();return; }
	SprintWeight=FMath::FInterpTo(SprintWeight,State.bSprinting ? 1.0f : 0.0f,Dt,State.bSprinting ? 4.5f : 18.0f);
	AimWeight=FMath::FInterpTo(AimWeight,State.bAiming ? 1.0f : 0.0f,Dt,12);
	GroundWeight=FMath::FInterpConstantTo(GroundWeight,State.bAirborne ? 0.0f : 1.0f,Dt,8);
	const float AirGoal=State.bAirborne ? FMath::Clamp(-Player->GetVelocity().Z/420.0f,-1.7f,1.7f) : 0;
	AirOffset=FMath::FInterpTo(AirOffset,AirGoal,Dt,10);
	const float Run=FMath::SmoothStep(0.0f,1.0f,SprintWeight),Ground=FMath::SmoothStep(0.0f,1.0f,GroundWeight);
	const AGameStateBase* GameState=GetWorld()->GetGameState();
	const float Now=GameState ? GameState->GetServerWorldTimeSeconds() : GetWorld()->GetTimeSeconds();
	const float Phase=(Now-State.GaitStartTime)*11.28f;
	const float Swing=FMath::Sin(Phase)*Ground,Step=FMath::Sin(Phase*2)*Ground;
	const bool Pistol=Weapon->GetWeaponProfile()==EShooterWeaponProfile::Pistol;
	// The visible skeletal root includes network smoothing. Carrying goals
	// must share that root instead of following the unsmoothed capsule ahead.
	const FTransform MeshBase(Player->GetBaseRotationOffset(),Player->GetBaseTranslationOffset(),Source->GetRelativeScale3D());
	const FTransform ActorBasis=MeshBase.Inverse()*Source->GetComponentTransform();
	const float RootToFeet=Player->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
	const FTransform Display=GetComponentTransform();
	FTransform RightWorld=Base[RightIndex]*Display,LeftWorld=Base[LeftIndex]*Display;
	USkeletalMeshComponent* Gun=Weapon->GetThirdPersonMesh();
	const FTransform HandSocket=Source->GetSocketTransform(TEXT("HandGrip_R")).GetRelativeTransform(Source->GetSocketTransform(TEXT("hand_r")));
	const FTransform SourceGun=Gun->GetRelativeTransform()*HandSocket*RightWorld;
	const FTransform LeftGrip=LeftWorld.GetRelativeTransform(SourceGun);
	const FVector Muzzle=Gun->GetSocketTransform(Weapon->GetMuzzleSocketName(),RTS_Component).GetLocation();
	const FVector Barrel=SourceGun.TransformVectorNoScale(Muzzle.GetSafeNormal()).GetSafeNormal();
	FRotator View=State.GetViewRotation();View.Pitch=FMath::Clamp(FRotator::NormalizeAxis(View.Pitch),-89.0f,89.0f);
	const float SinceShot=Now-State.LastShotTime;
	const float Kick=SinceShot>=0 && SinceShot<.3f ? (1-FMath::Exp(-140*SinceShot))*FMath::Exp(-20*SinceShot) : 0;
	const float KickPitch=Pistol ? 2.2f : Weapon->GetWeaponProfile()==EShooterWeaponProfile::Launcher ? 2.8f : 1.2f;
	View.Pitch+=KickPitch*Kick;View.Yaw+=FMath::Sin(State.ShotSequence*2.39996f)*.3f*Kick;
	FQuat DesiredHand=(FQuat::FindBetweenNormals(Barrel,View.Vector())*RightWorld.GetRotation()).GetNormalized();
	FVector RightPosition=RightWorld.GetLocation()+ActorBasis.TransformVectorNoScale(FVector(AimWeight*(Pistol ? 11 : 2)-Kick*.6f,0,AimWeight*(Pistol ? 16 : 11)));
	// Actor location is the capsule centre. Authored carry/pole heights are
	// measured from the feet, so convert them before solving either arm.
	const FVector Carry=Pistol ? FVector(17,23,137-RootToFeet) : FVector(16,20,130-RootToFeet);
	const FRotator CarryDirection(Pistol ? 58.0f : -20.0f,ActorBasis.Rotator().Yaw+(Pistol ? -5 : -12),Pistol ? -6 : 9);
	const FQuat CarryHand=(FQuat(CarryDirection.Vector(),FMath::DegreesToRadians(CarryDirection.Roll))*FQuat::FindBetweenNormals(Barrel,CarryDirection.Vector())*RightWorld.GetRotation()).GetNormalized();
	DesiredHand=FQuat::Slerp(DesiredHand,CarryHand,Run).GetNormalized();
	RightPosition=FMath::Lerp(RightPosition,ActorBasis.TransformPosition(Carry+FVector(Step*.7f,Swing*1.5f,Step*.7f+AirOffset)),Run);
	float SwitchLower=0;
	if (State.bSwitching)
	{
		const float P=FMath::Clamp((Now-State.SwitchStartTime)/FMath::Max(State.SwitchDuration,.1f),0.0f,1.0f);
		const float Lower=State.bDrawing ? 1-FMath::SmoothStep(0.0f,1.0f,P) : FMath::SmoothStep(0.0f,1.0f,P);
		SwitchLower=Lower;
		RightPosition+=ActorBasis.TransformVectorNoScale(FVector(-8*Lower,0,-42*Lower));
		DesiredHand=(FQuat(ActorBasis.GetUnitAxis(EAxis::Y),FMath::DegreesToRadians(30*Lower))*DesiredHand).GetNormalized();
	}
	FTransform TargetRight=RightWorld;TargetRight.SetLocation(RightPosition);TargetRight.SetRotation(DesiredHand);
	const FTransform ActorTarget=TargetRight.GetRelativeTransform(ActorBasis);
	if (!bHandReady) { SmoothedRightActor=ActorTarget;bHandReady=true; }
	else
	{
		SmoothedRightActor.SetLocation(FMath::VInterpTo(SmoothedRightActor.GetLocation(),ActorTarget.GetLocation(),Dt,24));
		SmoothedRightActor.SetRotation(FQuat::Slerp(SmoothedRightActor.GetRotation(),ActorTarget.GetRotation(),1-FMath::Exp(-24*Dt)).GetNormalized());
	}
	TargetRight=SmoothedRightActor*ActorBasis;
	TargetRight=TargetRight.GetRelativeTransform(Display);
	const FVector RightPole=Display.InverseTransformPosition(ActorBasis.TransformPosition(FVector(-5,43,115-RootToFeet)));
	const FTransform SolvedRight=SolveArm(Base,false,TargetRight,RightPole)*Display;
	const FTransform DesiredGun=Gun->GetRelativeTransform()*HandSocket*SolvedRight;
	FTransform TargetLeft=LeftGrip*DesiredGun;
	if (Pistol && Run>.001f)
	{
		FTransform FreeHand=LeftWorld;
		FreeHand.SetLocation(ActorBasis.TransformPosition(FVector(-4+Swing*13,-24,104-RootToFeet+Step*.8f+AirOffset)));
		TargetLeft.Blend(TargetLeft,FreeHand,Run);
	}
	if (SwitchLower>.15f)
	{
		FTransform FreeHand=LeftWorld;FreeHand.SetLocation(ActorBasis.TransformPosition(FVector(-5,-26,112-RootToFeet)));
		TargetLeft.Blend(TargetLeft,FreeHand,FMath::SmoothStep(.15f,.7f,SwitchLower));
	}
	const FVector LeftPole=Display.InverseTransformPosition(ActorBasis.TransformPosition(FVector(-4,-43,113-RootToFeet)));
	SolveArm(Base,true,TargetLeft.GetRelativeTransform(Display),LeftPole);
	RefreshBoneTransforms();
}
