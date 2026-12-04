// Copyright Epic Games, Inc. All Rights Reserved.


#include "ShooterCharacter.h"
#include "ShooterViewmodelComponent.h"
#include "ShooterWeapon.h"
#include "EnhancedInputComponent.h"
#include "Components/InputComponent.h"
#include "Components/PawnNoiseEmitterComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/CapsuleComponent.h"
#include "Engine/World.h"
#include "Camera/CameraComponent.h"
#include "TimerManager.h"
#include "ShooterGameMode.h"
#include "Kismet/GameplayStatics.h"
#include "Sound/SoundBase.h"
#include "InputCoreTypes.h"
#include "Animation/AnimSequenceBase.h"
#include "Animation/AnimMontage.h"
#include "Components/PoseableMeshComponent.h"
#include "Animation/AnimSequence.h"
#include "Animation/Skeleton.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Net/UnrealNetwork.h"
#include "World/FGHoverBikeComponent.h"
#include "ShooterPlayerController.h"
#include "GameFramework/GameStateBase.h"
#include "World/FGWorldDirector.h"
#include "ShooterThirdPersonPresentation.h"

AShooterCharacter::AShooterCharacter()
{
	// create the noise emitter component
	PawnNoiseEmitter = CreateDefaultSubobject<UPawnNoiseEmitterComponent>(TEXT("Pawn Noise Emitter"));
	Viewmodel = CreateDefaultSubobject<UShooterViewmodelComponent>(TEXT("Viewmodel"));
	HoverBike=CreateDefaultSubobject<UFGHoverBikeComponent>(TEXT("Hover bike transport"));
	ArmsPresentation=CreateDefaultSubobject<UPoseableMeshComponent>(TEXT("Paired First Person Arms"));
	ArmsPresentation->SetupAttachment(GetFirstPersonMesh());
	ArmsPresentation->SetOnlyOwnerSee(true);
	ArmsPresentation->SetFirstPersonPrimitiveType(EFirstPersonPrimitiveType::FirstPerson);
	ArmsPresentation->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	ArmsPresentation->SetCastShadow(false);
	ArmsPresentation->SetCanEverAffectNavigation(false);
	ArmsPresentation->bUseAttachParentBound=true;
	ThirdPersonPresentation=CreateDefaultSubobject<UShooterThirdPersonPresentation>(TEXT("Network character presentation"));
	ThirdPersonPresentation->SetupAttachment(GetCapsuleComponent());
	ThirdPersonPresentation->AddTickPrerequisiteComponent(GetMesh());

	// configure movement
	GetCharacterMovement()->RotationRate = FRotator(0.0f, 600.0f, 0.0f);
	PrimaryActorTick.bCanEverTick = true;
}

void AShooterCharacter::BeginPlay()
{
	Super::BeginPlay();
	if (!IsLocallyControlled()) { GetFirstPersonMesh()->SetAnimInstanceClass(nullptr); }
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->RegisterPhaseActor(this); }
	// Ground telegraphs must remain on the world rather than recolor the
	// paired viewmodel in front of the camera.
	GetFirstPersonMesh()->SetReceivesDecals(false);
	ArmsPresentation->SetReceivesDecals(false);

	// reset HP to max
	if (HasAuthority()) { CurrentHP = MaxHP; LastHealthDamageTime=GetWorld()->GetTimeSeconds(); }

	// update the HUD
	OnDamaged.Broadcast(1.0f);
	// Animation belongs to the hands/body, never to the player's viewpoint.
	// Preserve the established eye position while removing head-bone camera bob.
	GetFirstPersonCameraComponent()->AttachToComponent(GetCapsuleComponent(),FAttachmentTransformRules::KeepWorldTransform);
	FirstPersonRestTransform = GetFirstPersonMesh()->GetRelativeTransform();
	SetupLocalPresentation();
	Viewmodel->AddTickPrerequisiteComponent(GetFirstPersonMesh());
	BaseFieldOfView = GetFirstPersonCameraComponent()->FieldOfView;
	BaseFirstPersonFOV = GetFirstPersonCameraComponent()->FirstPersonFieldOfView;
	GetFirstPersonCameraComponent()->PostProcessSettings.bOverride_MotionBlurAmount=true;
	GetFirstPersonCameraComponent()->PostProcessSettings.MotionBlurAmount=0.0f;
	BaseWalkSpeed = GetCharacterMovement()->MaxWalkSpeed;
	if (!StartingWeapon.IsNull() && HasAuthority()) { AddWeaponClass(StartingWeapon.LoadSynchronous()); }
	if (HasAuthority())
	{
		for (const TSoftClassPtr<AShooterWeapon>& WeaponClass : AdditionalStartingWeapons)
		{
			if (OwnedWeapons.Num() >= 3) { break; }AddWeaponClass(WeaponClass.LoadSynchronous());
		}
		DoEquipWeaponSlot(0);
	}
	bWeaponLoadoutReady = true;
}

void AShooterCharacter::PawnClientRestart() { Super::PawnClientRestart();SetupLocalPresentation();OnRep_Inventory(); }
void AShooterCharacter::SetupLocalPresentation()
{
	if (IsLocallyControlled() && !bLocalArmsInitialized)
	{
		bLocalArmsInitialized=true;
		if (CurrentWeapon && Controller) { GetFirstPersonMesh()->SetAnimInstanceClass(CurrentWeapon->GetFirstPersonAnimInstanceClass()); }
		// Keep the display mesh's component transform independent of the source
		// mesh correction. Cancelling that moving parent in bone space yielded
		// unstable skinning history even when measured wrist positions were fixed.
		ArmsPresentation->AttachToComponent(GetCapsuleComponent(),FAttachmentTransformRules::KeepWorldTransform);
		ArmsPresentation->bUseAttachParentBound=false;
		ArmsPresentation->SetBoundsScale(2.0f);
		ArmsPresentation->SetSkinnedAssetAndUpdate(ArmsMeshAsset ? ArmsMeshAsset.Get() : GetFirstPersonMesh()->GetSkeletalMeshAsset());
		for (int32 I=0;I<GetFirstPersonMesh()->GetNumMaterials();++I)
		{
			// This mesh has no head. Manny's camera-distance head cutout was
			// also slicing nearby reload hands into thin strips.
			if (UMaterialInstanceDynamic* Material=ArmsPresentation->CreateDynamicMaterialInstance(I,GetFirstPersonMesh()->GetMaterial(I)))
			{
				Material->SetScalarParameterValue(TEXT("Head Cutout"),0.0f);
			}
		}
		GetFirstPersonMesh()->SetVisibility(false,false);
		GetFirstPersonMesh()->VisibilityBasedAnimTickOption=EVisibilityBasedAnimTickOption::AlwaysTickPoseAndRefreshBones;
		ArmsPresentation->SetComponentTickEnabled(false);
	}
}

void AShooterCharacter::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority()) { OnRep_Inventory(); }
	if (IsLocallyControlled() && !HasAuthority() && GetWorld()->GetTimeSeconds()>=NextAimUpdateTime && Controller)
	{
		const FRotator View=Controller->GetControlRotation();
		if (bWantsToFire || bAimHeld || !bHasSentMotionView || FMath::Abs(FRotator::NormalizeAxis(View.Pitch-LastSentMotionView.Pitch))>.2f || FMath::Abs(FRotator::NormalizeAxis(View.Yaw-LastSentMotionView.Yaw))>.2f)
		{
			ServerUpdateAim(View);LastSentMotionView=View;bHasSentMotionView=true;
		}
		NextAimUpdateTime=GetWorld()->GetTimeSeconds()+.05f;
	}
	const AShooterPlayerController* SessionPC=Cast<AShooterPlayerController>(Controller);
	if (HasAuthority() && CurrentHP>0 && CurrentHP<MaxHP && (!SessionPC || !SessionPC->bRegionTravelPending))
	{
		// Account only for the part of this frame after the damage-free delay.
		const float ReadyTime=LastHealthDamageTime+HealthRecoveryDelay;
		const float HealDt=FMath::Clamp(GetWorld()->GetTimeSeconds()-ReadyTime,0.0f,DeltaSeconds);
		if (HealDt>0 && HealthRecoveryFractionPerSecond>0)
		{
			CurrentHP=FMath::Min(MaxHP,CurrentHP+MaxHP*HealthRecoveryFractionPerSecond*HealDt);
			OnRep_CurrentHP();
		}
	}
	const float Dt = FMath::Min(DeltaSeconds, 0.1f);
	if (HasAuthority() || IsLocallyControlled()) { UpdateCombatMovement(Dt); }
	else if (!MotionState.bMounted)
	{
		AimBlend=FMath::FInterpTo(AimBlend,MotionState.bAiming ? 1.0f : 0.0f,Dt,12);
		GetCharacterMovement()->MaxWalkSpeed=MotionState.bSprinting ? BaseWalkSpeed*1.5f : FMath::Lerp(BaseWalkSpeed,BaseWalkSpeed*.64f,AimBlend);
	}
	if (HasAuthority()) { PublishMotionState(); }
	if (!IsLocallyControlled() || IsHoverBikeMounted()) { return; }
	CameraPunch *= FMath::Exp(-22.0f * Dt);
	ShotBloom *= FMath::Exp(-9.0f * Dt);
	SwayYaw *= FMath::Exp(-12.0f * Dt);
	SwayPitch *= FMath::Exp(-12.0f * Dt);
	HitFeedbackRemaining = FMath::Max(0.0f, HitFeedbackRemaining - Dt);
	// A slightly overdamped return cannot cross the resting grip and rebound.
	// The previous underdamped spring produced a forward/back flutter after firing.
	float Remaining = Dt;
	while (Remaining > SMALL_NUMBER)
	{
		const float Step = FMath::Min(Remaining, 1.0f / 240.0f);
		WeaponKickVelocity += (-280.0f * WeaponKick - 34.0f * WeaponKickVelocity) * Step;
		WeaponKick += WeaponKickVelocity * Step;
		Remaining -= Step;
	}
	if (FMath::Abs(WeaponKick)<.001f && FMath::Abs(WeaponKickVelocity)<.02f) { WeaponKick=WeaponKickVelocity=0.0f; }
	UCameraComponent* Camera = GetFirstPersonCameraComponent();
	Camera->SetFieldOfView(FMath::Lerp(BaseFieldOfView,65.0f,AimBlend));
	Camera->FirstPersonFieldOfView = FMath::Lerp(BaseFirstPersonFOV,57.0f,AimBlend);
	Camera->ClearAdditiveOffset();
	Camera->AddAdditiveOffset(FTransform(FRotator(CameraPunch * 0.3f * CameraRecoilScale, 0.0f, 0.0f)), 0.0f);
	const bool bGrounded = GetCharacterMovement()->IsMovingOnGround();
	// Carry an existing sprint through a jump/fall. Airborne input alone must
	// not start a new sprint, and the usual combat/release gates still apply.
	const bool bSprinting=bGameplaySprinting;
	if (!bSprinting) { bSprintSwitchCarry=false; }
	if (!bSwitchingWeapons || (bDrawingWeapon && bHeldPoseReady)) { UpdateSprintAnimation(bSprinting); }
	else if (!bSprinting) { StopSprintAnimation(); }
	// Remove only the lateral footfall swing in flight. A short bounded blend
	// avoids a pose snap at takeoff and restores the same cycle after landing.
	SprintGroundSwayBlend=FMath::FInterpConstantTo(SprintGroundSwayBlend,bGrounded ? 1.0f : 0.0f,Dt,8.0f);
	MovementBlend=FMath::FInterpTo(MovementBlend,bGrounded ? FMath::Clamp(GetVelocity().Size2D()/BaseWalkSpeed,0.0f,1.5f) : 0.0f,Dt,6.0f);
	if (bGrounded) { MovementPhase+=GetVelocity().Size2D()/BaseWalkSpeed*Dt*9.4f; }
	const float AirTarget=GetCharacterMovement()->IsFalling() ? FMath::Clamp(-GetVelocity().Z/420.0f,-1.7f,1.7f) : 0.0f;
	for (float Left=Dt;Left>SMALL_NUMBER;)
	{
		const float Step=FMath::Min(Left,1.0f/240.0f);
		AirCarryVelocity+=((AirTarget-AirCarryOffset)*90.0f-AirCarryVelocity*20.0f)*Step;
		AirCarryOffset+=AirCarryVelocity*Step;Left-=Step;
	}
}

void AShooterCharacter::UpdateCombatMovement(float Dt)
{
	if (IsHoverBikeMounted()) { bGameplaySprinting=false;bServerSprintCarry=false;return; }
	bool Reloading=CurrentWeapon && CurrentWeapon->IsReloading();
	AimBlend=FMath::FInterpTo(AimBlend,bAimHeld && !Reloading && !bSwitchingWeapons && !IsDead() ? 1.0f : 0.0f,Dt,12);
	if (PendingReloadWeapon.IsValid())
	{
		bAimHeld=false;
		if (IsDead() || bSwitchingWeapons || PendingReloadWeapon.Get()!=CurrentWeapon) { PendingReloadWeapon.Reset(); }
		else if (AimBlend<=.025f)
		{
			AimBlend=0;AShooterWeapon* Requested=PendingReloadWeapon.Get();PendingReloadWeapon.Reset();Requested->StartReload();
			Reloading=CurrentWeapon && CurrentWeapon->IsReloading();
		}
	}
	const bool Grounded=GetCharacterMovement()->IsMovingOnGround();
	const bool Carry=Grounded || (GetCharacterMovement()->IsFalling() && (bSprintPresentationActive || bSprintSwitchCarry || bServerSprintCarry));
	const float Forward=IsLocallyControlled() ? ForwardMoveInput : FVector::DotProduct(GetVelocity().GetSafeNormal2D(),GetActorForwardVector());
	bGameplaySprinting=bSprintHeld && Forward>.1f && GetVelocity().SizeSquared2D()>400 && Carry && !bAimHeld && !Reloading && !PendingReloadWeapon.IsValid() && !IsDead() && CurrentWeapon && !bWantsToFire && !CurrentWeapon->IsTriggerHeld();
	bServerSprintCarry=bGameplaySprinting;
	GetCharacterMovement()->MaxWalkSpeed=bGameplaySprinting ? BaseWalkSpeed*1.5f : FMath::Lerp(BaseWalkSpeed,BaseWalkSpeed*.64f,AimBlend);
	const float BlendSpeed=bGameplaySprinting ? 4.5f : (bWantsToFire || bAimHeld || Reloading ? 18.0f : 8.0f);
	SprintBlend=bWantsToFire ? FMath::FInterpConstantTo(SprintBlend,0.0f,Dt,8.5f) : FMath::FInterpTo(SprintBlend,bGameplaySprinting ? 1.0f : 0.0f,Dt,BlendSpeed);
	if (SprintFireReadyTime>=0)
	{
		if (!bWantsToFire || IsDead() || bSwitchingWeapons || !CurrentWeapon) { SprintFireReadyTime=-1; }
		else if (GetWorld()->GetTimeSeconds()>=SprintFireReadyTime && !Reloading) { SprintBlend=0;SprintFireReadyTime=-1;CurrentWeapon->StartFiring(); }
	}
}

void AShooterCharacter::FillMotionState(FFGShooterMotionState& State) const
{
	State.bInitialized=true;
	State.bMounted=IsHoverBikeMounted();State.bAirborne=GetCharacterMovement()->IsFalling();
	State.bSprinting=bGameplaySprinting && !State.bMounted && !IsDead();
	State.bReloading=CurrentWeapon && CurrentWeapon->IsReloading();
	State.bAiming=bAimHeld && !State.bReloading && !bSwitchingWeapons && !PendingReloadWeapon.IsValid() && !State.bMounted && !IsDead();
	State.bFiring=bWantsToFire && !State.bReloading && !bSwitchingWeapons && SprintFireReadyTime<0 && !State.bMounted && !IsDead();
	State.bSwitching=bSwitchingWeapons;State.bDrawing=bDrawingWeapon;
	State.SwitchStartTime=SwitchPhaseStartTime;State.SwitchDuration=bDrawingWeapon ? WeaponDrawDuration : WeaponStowDuration;
	State.WeaponProfile=CurrentWeapon ? static_cast<uint8>(CurrentWeapon->GetWeaponProfile()) : 0;
	const FRotator View=Controller ? Controller->GetControlRotation() : GetBaseAimRotation();
	State.AimPitchTenths=FMath::RoundToInt(FMath::Clamp(FRotator::NormalizeAxis(View.Pitch),-89.0f,89.0f)*10);
	State.AimYawTenths=FMath::RoundToInt(FRotator::NormalizeAxis(View.Yaw)*10);
}
void AShooterCharacter::PublishMotionState()
{
	FFGShooterMotionState Next=MotionState;FillMotionState(Next);
	if (Next.bSprinting && !MotionState.bSprinting) { Next.GaitStartTime=GetCombatTime(); }
	const bool Changed=!MotionState.bInitialized || Next.bSprinting!=MotionState.bSprinting || Next.bAiming!=MotionState.bAiming || Next.bAirborne!=MotionState.bAirborne || Next.bFiring!=MotionState.bFiring || Next.bReloading!=MotionState.bReloading || Next.bSwitching!=MotionState.bSwitching || Next.bDrawing!=MotionState.bDrawing || Next.bMounted!=MotionState.bMounted || Next.WeaponProfile!=MotionState.WeaponProfile;
	if (GetWorld()->GetTimeSeconds()-LastMotionRotationPublishTime<.05f && !Changed)
	{
		Next.AimPitchTenths=MotionState.AimPitchTenths;Next.AimYawTenths=MotionState.AimYawTenths;
	}
	else { LastMotionRotationPublishTime=GetWorld()->GetTimeSeconds(); }
	MotionState=Next;if (Changed) { ForceNetUpdate(); }
}
FFGShooterMotionState AShooterCharacter::GetMotionState() const
{
	FFGShooterMotionState State=MotionState;if (IsLocallyControlled()) { FillMotionState(State); }return State;
}
UPoseableMeshComponent* AShooterCharacter::GetThirdPersonPresentation() const { return ThirdPersonPresentation; }
void AShooterCharacter::NotifyAuthoritativeShot()
{
	if (!HasAuthority() || IsDead()) { return; }++MotionState.ShotSequence;MotionState.LastShotTime=GetCombatTime();ForceNetUpdate();
}

void AShooterCharacter::UpdateViewmodel(float DeltaSeconds)
{
	if (IsHoverBikeMounted()) { return; }
	const float SprintWeight=FMath::SmoothStep(0.0f,1.0f,SprintBlend);
	const float GroundSwayWeight=FMath::SmoothStep(0.0f,1.0f,SprintGroundSwayBlend);
	if (!IsLocallyControlled() || IsDead()) { return; }
	if (!IsValid(CurrentWeapon)) { return; }
	USkeletalMeshComponent* Hands = GetFirstPersonMesh();
	USkeletalMeshComponent* WeaponMesh = CurrentWeapon->GetFirstPersonMesh();
	if (!WeaponMesh->GetAttachParent()) { return; }
	UCameraComponent* Camera = GetFirstPersonCameraComponent();
	// Always start with the evaluated pose. Move the whole assembly, never
	// the weapon independently of the hand that grips it.
	Hands->SetRelativeTransform(FirstPersonRestTransform);
	const FTransform Base = Hands->GetComponentTransform();
	const FTransform Gun = WeaponMesh->GetComponentTransform();
	const FTransform Eye = Camera->GetComponentTransform();
	FQuat Correction = FQuat::Identity;
	FVector Translation = FVector::ZeroVector;
	const float Time = GetWorld()->GetTimeSeconds();
	if (!bHeldPoseReady && Time>=HeldPoseReadyTime)
	{
		HeldWeaponCameraTransform=Gun.GetRelativeTransform(Eye);
		bHeldPoseReady=true;
		CaptureGripPose();
		// A live transitional pose must never become a permanently canted
		// firing reference. Align the actual bore axes, keeping the right grip.
		const FQuat Bore=WeaponMesh->GetSocketTransform(CurrentWeapon->GetMuzzleSocketName(),RTS_Component).GetRotation();
		const FVector Grip=HeldHandGrips[1].GetLocation()*HeldWeaponCameraTransform.GetScale3D();
		const FVector Pivot=HeldWeaponCameraTransform.TransformPosition(HeldHandGrips[1].GetLocation());
		HeldWeaponCameraTransform.SetRotation(Bore.Inverse().GetNormalized());
		HeldWeaponCameraTransform.SetLocation(Pivot-HeldWeaponCameraTransform.GetRotation().RotateVector(Grip));
	}
	const float ReloadAge = Time-ReloadPoseStartTime;
	if (bSwitchingWeapons && !bDrawingWeapon)
	{
		const FTransform Desired = SwitchWeaponCameraTransform * Eye;
		Correction = Desired.GetRotation()*Gun.GetRotation().Inverse();
		Translation = Desired.GetLocation()-Correction.RotateVector(Gun.GetLocation());
	}
	else if (CurrentWeapon->IsReloading() && ReloadAge < ReloadPoseDuration)
	{
		// Keep the receiver in view. The support arm reaches the actual reload
		// part with bounded IK instead of the template's sweeping reload pose.
		const float P = FMath::Clamp(ReloadAge/FMath::Max(ReloadPoseDuration,0.1f),0.0f,1.0f);
		const float Arc = FMath::Sin(PI*P);
		const float Restraint=CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle ? .18f : .65f;
		FTransform Desired = ReloadWeaponCameraTransform * Eye;
		if (bHeldPoseReady)
		{
			FTransform Settled;
			Settled.Blend(Desired,HeldWeaponCameraTransform*Eye,FMath::SmoothStep(.58f,1.0f,P));
			Desired=Settled;
		}
		if (CurrentWeapon->GetWeaponProfile()!=EShooterWeaponProfile::Launcher)
		{
			// Seat the magazine while canted right, then level the complete
			// hand/gun assembly BEFORE touching the bolt or pistol slide.
			const float LevelEnd=CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle ? .73f : .72f;
			const float Cant=FMath::SmoothStep(.015f,.10f,P)*(1.0f-FMath::SmoothStep(.66f,LevelEnd,P));
			const FQuat Roll=Eye.GetRotation()*FRotator(0,0,7.0f*Cant).Quaternion()*Eye.GetRotation().Inverse();
			const FVector Grip=bGripPoseReady ? HeldHandGrips[1].GetLocation()*Desired.GetScale3D() : FVector::ZeroVector;
			const FVector Pivot=Desired.GetLocation()+Desired.GetRotation().RotateVector(Grip);
			Desired.SetRotation((Roll*Desired.GetRotation()).GetNormalized());
			Desired.SetLocation(Pivot-Desired.GetRotation().RotateVector(Grip));
		}
		if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Pistol)
		{
			// The magazine seats at .66. Only then raise the pistol to rack the
			// slide; release and return to its original grip at the end of reload.
			const float RackLift=FMath::SmoothStep(.72f,.79f,P)*(1-FMath::SmoothStep(.92f,1.0f,P));
			const FQuat Lift=Eye.GetRotation()*FRotator(24.0f*RackLift,0,0).Quaternion()*Eye.GetRotation().Inverse();
			const FVector Grip=bGripPoseReady ? HeldHandGrips[1].GetLocation()*Desired.GetScale3D() : FVector::ZeroVector;
			const FVector Pivot=Desired.GetLocation()+Desired.GetRotation().RotateVector(Grip);
			Desired.SetRotation((Lift*Desired.GetRotation()).GetNormalized());
			Desired.SetLocation(Pivot-Desired.GetRotation().RotateVector(Grip));
		}
		else if (CurrentWeapon->GetWeaponProfile()!=EShooterWeaponProfile::Rifle)
		{
			const FQuat Tilt = Eye.GetRotation()*FRotator(-2.0f*Arc*Restraint,-5.0f*Arc*Restraint,6.0f*Arc*Restraint).Quaternion()*Eye.GetRotation().Inverse();
			Desired.SetRotation(Tilt*Desired.GetRotation());
			Desired.AddToTranslation(Eye.TransformVectorNoScale(FVector(6.0f*Arc*Restraint,0.0f,4.0f*Arc*Restraint)));
		}
		// Never hand the weapon back to the full-body animation during the last
		// 160ms. That blend amplified its wrist rotation into a violent gun shake.
		Correction=Desired.GetRotation()*Gun.GetRotation().Inverse();
		Translation=Desired.GetLocation()-Correction.RotateVector(Gun.GetLocation());
	}
	else if (SprintWeight>0.001f && (!bSwitchingWeapons || (bDrawingWeapon && bHeldPoseReady && bSprintPresentationActive)) && AimBlend<0.05f)
	{
		FTransform Desired=SprintWeaponCameraTransform*Eye;
		const FVector Rest=Eye.InverseTransformPosition(Desired.GetLocation());
		// The authored cycle's weapon translation jitters in depth. Keep its
		// carry anchor stable; the small paired stride below supplies weight.
		FVector Carry=SprintCarryCameraTransform.GetLocation();
		Carry.X=FMath::Clamp(Carry.X,Rest.X-8,Rest.X+8);
		Carry.Y=FMath::Clamp(Carry.Y,Rest.Y-12,Rest.Y+12);
		// Keep the carried receiver inside the first-person projection. The
		// full-body jog's low hand height otherwise puts it below the viewport.
		Carry.Z=Rest.Z-2.0f;
		// Keep the original authored jog's canted carry orientation. Bound its
		// travel near the body instead of replacing it with the idle firing pose.
		const FQuat CarryRotation=SprintCarryCameraTransform.GetRotation();
		FRotator AuthoredSwing=((Eye.GetRotation().Inverse()*Gun.GetRotation())*CarryRotation.Inverse()).Rotator();
		AuthoredSwing.Yaw*=GroundSwayWeight;
		AuthoredSwing.Roll*=GroundSwayWeight;
		AuthoredSwing.Pitch*=GroundSwayWeight;
		FQuat AuthoredRotation=FQuat::Slerp(CarryRotation,(AuthoredSwing.Quaternion()*CarryRotation).GetNormalized(),.04f).GetNormalized();
		if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Pistol)
		{
			// One-handed high carry for pistols only; align the actual bore upward.
			const FQuat Muzzle=WeaponMesh->GetSocketTransform(CurrentWeapon->GetMuzzleSocketName(),RTS_Component).GetRotation();
			AuthoredRotation=(FRotator(58.0f,0,-7.0f).Quaternion()*Muzzle.Inverse()).GetNormalized();
			Carry=FVector(Rest.X-12.0f,Rest.Y+3.0f,Rest.Z+2.0f);
		}
		Desired.SetLocation(Eye.TransformPosition(Carry));
		SmoothedSprintRotationCamera=FQuat::Slerp(SmoothedSprintRotationCamera,AuthoredRotation,1-FMath::Exp(-12*FMath::Min(DeltaSeconds,.1f))).GetNormalized();
		Desired.SetRotation(Eye.GetRotation()*SmoothedSprintRotationCamera);
		// Always correct the animated gun, even at the start of the blend. Leaving
		// a fraction of the raw reload/jog pose caused a jump on sprint entry.
		FTransform CarryPose;
		CarryPose.Blend(SprintWeaponCameraTransform*Eye,Desired,SprintWeight);
		Correction=(CarryPose.GetRotation()*Gun.GetRotation().Inverse()).GetNormalized();
		Translation=CarryPose.GetLocation()-Correction.RotateVector(Gun.GetLocation());
	}
	else if (AimBlend > KINDA_SMALL_NUMBER && !bSwitchingWeapons)
	{
		// Align the actual rear sight with the eye axis, including orientation.
		// A sideways mesh offset alone cannot center an animated sight.
		const FTransform Muzzle = WeaponMesh->GetSocketTransform(CurrentWeapon->GetMuzzleSocketName(),RTS_Component);
		const FQuat DesiredRotation = Eye.GetRotation()*Muzzle.GetRotation().Inverse();
		const FVector DesiredSight = Eye.GetLocation()+Camera->GetForwardVector()*CurrentWeapon->GetSightEyeRelief();
		const FTransform Aligned(DesiredRotation,DesiredSight-DesiredRotation.RotateVector(CurrentWeapon->GetSightLocation()*Gun.GetScale3D()),Gun.GetScale3D());
		FTransform Desired;
		Desired.Blend(bHeldPoseReady ? HeldWeaponCameraTransform*Eye : Gun,Aligned,AimBlend);
		Correction=Desired.GetRotation()*Gun.GetRotation().Inverse();
		Translation=Desired.GetLocation()-Correction.RotateVector(Gun.GetLocation());
	}
	else if (bHeldPoseReady && !bSwitchingWeapons)
	{
		const FTransform Desired=HeldWeaponCameraTransform*Eye;
		Correction=Desired.GetRotation()*Gun.GetRotation().Inverse();
		Translation=Desired.GetLocation()-Correction.RotateVector(Gun.GetLocation());
	}
	const float MotionScale=(1.0f-AimBlend*0.92f)*(CurrentWeapon->IsReloading() ? 0.25f : 1.0f)*FMath::Lerp(1.0f,.18f,SprintWeight);
	const float Bob=FMath::Sin(MovementPhase*2.0f)*MovementBlend*MotionScale*GroundSwayWeight;
	const float Stride=FMath::Sin(MovementPhase)*MovementBlend*MotionScale*FMath::Lerp(1.0f,GroundSwayWeight,SprintWeight);
	// A quicker paired stride reads as running; keep it on the weapon/arms,
	// with the stable carry anchor and no forward oscillation or camera bob.
	const float RunSway=FMath::Sin(MovementPhase*.8f)*SprintWeight*GroundSwayWeight;
	const float RunWeight=FMath::Sin(MovementPhase*1.6f)*SprintWeight*GroundSwayWeight;
	float Lower = 0.0f;
	if (bSwitchingWeapons)
	{
		const float P = FMath::Clamp((GetCombatTime()-SwitchPhaseStartTime)/(bDrawingWeapon ? WeaponDrawDuration : WeaponStowDuration),0.0f,1.0f);
		const float Smooth = P*P*(3.0f-2.0f*P);
		Lower = bDrawingWeapon ? 1.0f-Smooth : Smooth;
	}
	const float SwayScale = 1.0f-AimBlend*0.95f;
	const FQuat Punch = Eye.GetRotation()*FRotator(WeaponKick*0.40f+SwayPitch*SwayScale+Bob*0.14f-SprintWeight*3.0f+RunWeight*.45f,SwayYaw*0.25f*SwayScale,Stride*0.14f+RunSway*2.5f).Quaternion()*Eye.GetRotation().Inverse();
	const FVector Pivot = Eye.GetLocation();
	FVector Position = Correction.RotateVector(Base.GetLocation())+Translation;
	Position = Pivot+Punch.RotateVector(Position-Pivot);
	Position += Eye.TransformVectorNoScale(FVector(-WeaponKick*0.80f-Lower*5.0f,SwayYaw*0.12f*SwayScale+Stride*0.28f+RunSway*3.6f,Bob*0.24f+RunWeight*.9f+AirCarryOffset*SprintWeight-Lower*65.0f-SprintWeight*1.5f));
	Hands->SetWorldLocationAndRotation(Position,Punch*Correction*Base.GetRotation());
	UpdateArmsPresentation(DeltaSeconds);
	CurrentWeapon->UpdateReloadPresentation(ArmsPresentation);
}

void AShooterCharacter::UpdateArmsPresentation(float DeltaSeconds)
{
	if (IsHoverBikeMounted()) { return; }
	const float SprintWeight=FMath::SmoothStep(0.0f,1.0f,SprintBlend);
	USkeletalMeshComponent* Source=GetFirstPersonMesh();
	const FTransform Display=ArmsPresentation->GetComponentTransform();
	if (!ArmsPresentation->GetSkinnedAsset()) { return; }
	ArmsPresentation->CopyPoseFromSkeletalComponent(Source);
	for (const auto& Finger : HeldFingerRotations)
	{
		const int32 Index=ArmsPresentation->GetBoneIndex(Finger.Key);
		if (ArmsPresentation->BoneSpaceTransforms.IsValidIndex(Index)) { ArmsPresentation->BoneSpaceTransforms[Index].SetRotation(Finger.Value); }
	}
	FVector PalmTarget;
	float Weight=0.0f;
	const FTransform Gun=CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform();
	const bool bReloadTarget=CurrentWeapon->GetReloadPalmTarget(PalmTarget,Weight);
	if (bReloadTarget) { ReloadHandLocalTarget=Gun.InverseTransformPosition(PalmTarget); }
	const float HandBlendSpeed=bReloadTarget && CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle ? 35.0f : 18.0f;
	ReloadHandBlend=FMath::FInterpTo(ReloadHandBlend,Weight,FMath::Min(DeltaSeconds,0.1f),HandBlendSpeed);
	PalmTarget=Gun.TransformPosition(ReloadHandLocalTarget);
	Weight=ReloadHandBlend;
	FTransform LeftHand=bGripPoseReady ? (HeldHandGrips[0]*Gun).GetRelativeTransform(Source->GetComponentTransform()) : Source->GetSocketTransform(TEXT("hand_l"),RTS_Component);
	if (SprintWeight>0.001f && !bReloadTarget)
	{
		FTransform Grip=(SprintLeftHandGrip*Gun).GetRelativeTransform(Source->GetComponentTransform());
		if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Pistol)
		{
			const FTransform SprintEye=GetFirstPersonCameraComponent()->GetComponentTransform();
			const float Stride=FMath::Sin(MovementPhase*.8f)*FMath::SmoothStep(0.0f,1.0f,SprintGroundSwayBlend);
			const FVector FreeHand=SprintEye.TransformPosition(FVector(28,-18+Stride*2.5f,-28+FMath::Sin(MovementPhase*1.6f)*.9f*FMath::SmoothStep(0.0f,1.0f,SprintGroundSwayBlend)+AirCarryOffset));
			Grip.SetLocation(Source->GetComponentTransform().InverseTransformPosition(FreeHand));
			if (bGripPoseReady) { Grip.SetRotation(Source->GetComponentQuat().Inverse()*SprintEye.GetRotation()*HeldWeaponCameraTransform.GetRotation()*HeldHandGrips[0].GetRotation()); }
		}
		FTransform Held;
		Held.Blend(LeftHand,Grip,SprintWeight);
		LeftHand=Held;
		for (const auto& Finger : SprintFingerRotations)
		{
			const int32 Index=ArmsPresentation->GetBoneIndex(Finger.Key);
			if (ArmsPresentation->BoneSpaceTransforms.IsValidIndex(Index))
			{
				FTransform& Local=ArmsPresentation->BoneSpaceTransforms[Index];
				Local.SetRotation(FQuat::Slerp(Local.GetRotation(),Finger.Value,SprintWeight).GetNormalized());
			}
		}
	}
	if (Weight>0.001f)
	{
		UAnimSequence* Sequence=Cast<UAnimSequence>(CurrentWeapon->GetReloadAnimation());
		const float SlideAlpha=CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Pistol ? FMath::SmoothStep(.72f,.79f,CurrentWeapon->GetReloadProgress())*(1.0f-FMath::SmoothStep(.92f,1.0f,CurrentWeapon->GetReloadProgress())) : 0.0f;
		FQuat DesiredHandWorld=Source->GetComponentQuat()*LeftHand.GetRotation();
		if (Sequence && Sequence->GetSkeleton())
		{
			const FReferenceSkeleton& Skeleton=Sequence->GetSkeleton()->GetReferenceSkeleton();
			auto SampleComponent=[Sequence,&Skeleton](FName Name,float Sample)
			{
				FTransform Result=FTransform::Identity;
				for (int32 I=Skeleton.FindBoneIndex(Name);I!=INDEX_NONE;I=Skeleton.GetParentIndex(I))
				{
					FTransform Local;
					Sequence->GetBoneTransform(Local,FSkeletonPoseBoneIndex(I),FAnimExtractContext(Sequence->GetPlayLength()*Sample),false);
					Result=Result*Local;
				}
				return Result;
			};
			const FTransform SocketInHand=Source->GetSocketTransform(FirstPersonWeaponSocket,RTS_Component).GetRelativeTransform(Source->GetSocketTransform(TEXT("hand_r"),RTS_Component));
			auto GripRotation=[&](float Sample)
			{
				const FTransform AnimatedGun=SocketInHand*SampleComponent(TEXT("hand_r"),Sample);
				return SampleComponent(TEXT("hand_l"),Sample).GetRelativeTransform(AnimatedGun).GetRotation();
			};
			FQuat RelativeGrip=GripRotation(0.13f);
			if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle)
			{
				const float P=CurrentWeapon->GetReloadProgress();
				const float HandleGrip=FMath::SmoothStep(.65f,.74f,P)*(1.0f-FMath::SmoothStep(.90f,.99f,P));
				RelativeGrip=FQuat(FVector::YAxisVector,HALF_PI*HandleGrip)*RelativeGrip;
			}
			if (SlideAlpha>0.0f) { RelativeGrip=FQuat::Slerp(RelativeGrip,GripRotation(0.66f),SlideAlpha).GetNormalized(); }
			if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Launcher) { RelativeGrip=FQuat(FVector::YAxisVector,HALF_PI)*RelativeGrip; }
			DesiredHandWorld=Gun.GetRotation()*RelativeGrip;
			for (const TCHAR* Finger : {TEXT("index"),TEXT("middle"),TEXT("ring"),TEXT("pinky"),TEXT("thumb")})
			{
				for (int32 Joint=1;Joint<=3;++Joint)
				{
					const FName Bone(*FString::Printf(TEXT("%s_0%d_l"),Finger,Joint));
					const int32 Index=ArmsPresentation->GetBoneIndex(Bone);
					const int32 AnimationIndex=Skeleton.FindBoneIndex(Bone);
					if (AnimationIndex==INDEX_NONE || !ArmsPresentation->BoneSpaceTransforms.IsValidIndex(Index)) { continue; }
					FTransform FingerPose;
					Sequence->GetBoneTransform(FingerPose,FSkeletonPoseBoneIndex(AnimationIndex),FAnimExtractContext(Sequence->GetPlayLength()*0.13f),false);
					FQuat FingerRotation=FingerPose.GetRotation();
					if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle)
					{
						if (const FQuat* Held=HeldFingerRotations.Find(Bone)) { FingerRotation=*Held; }
					}
					if (SlideAlpha>0.0f)
					{
						Sequence->GetBoneTransform(FingerPose,FSkeletonPoseBoneIndex(AnimationIndex),FAnimExtractContext(Sequence->GetPlayLength()*0.66f),false);
						FingerRotation=FQuat::Slerp(FingerRotation,FingerPose.GetRotation(),SlideAlpha).GetNormalized();
					}
					FTransform& Local=ArmsPresentation->BoneSpaceTransforms[Index];
					Local.SetRotation(FQuat::Slerp(Local.GetRotation(),FingerRotation,Weight).GetNormalized());
					if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle && FCString::Strcmp(Finger,TEXT("thumb"))!=0)
					{
						const float P=CurrentWeapon->GetReloadProgress();
						const float HandleGrip=FMath::SmoothStep(.65f,.74f,P)*(1.0f-FMath::SmoothStep(.90f,.99f,P));
						const float Grasp=FMath::Max3(1.0f-FMath::SmoothStep(.17f,.22f,P),FMath::SmoothStep(.30f,.36f,P)*(1.0f-FMath::SmoothStep(.64f,.70f,P)),FMath::SmoothStep(.69f,.76f,P)*(1.0f-FMath::SmoothStep(.88f,.94f,P)));
						FQuat ParentInHand=FQuat::Identity;
						for (int32 Parent=Skeleton.GetParentIndex(AnimationIndex); Parent!=INDEX_NONE && Skeleton.GetBoneName(Parent)!=TEXT("hand_l"); Parent=Skeleton.GetParentIndex(Parent))
						{
							const int32 ParentBone=ArmsPresentation->GetBoneIndex(Skeleton.GetBoneName(Parent));
							if (ArmsPresentation->BoneSpaceTransforms.IsValidIndex(ParentBone)) { ParentInHand=ArmsPresentation->BoneSpaceTransforms[ParentBone].GetRotation()*ParentInHand; }
						}
						const float Degrees=Joint==1 ? FMath::Lerp(22.0f,45.0f,HandleGrip) : Joint==2 ? FMath::Lerp(12.0f,25.0f,HandleGrip) : FMath::Lerp(10.0f,20.0f,HandleGrip);
						const FQuat Curl=ParentInHand.Inverse()*FQuat(FVector::ZAxisVector,-FMath::DegreesToRadians(Degrees)*Grasp*Weight)*ParentInHand;
						Local.SetRotation((Curl*Local.GetRotation()).GetNormalized());
					}
				}
			}
			if (CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle)
			{
				const int32 Thumb=ArmsPresentation->GetBoneIndex(TEXT("thumb_01_l"));
				const int32 Next=ArmsPresentation->GetBoneIndex(TEXT("thumb_02_l"));
				const int32 AnimThumb=Skeleton.FindBoneIndex(TEXT("thumb_01_l"));
				if (ArmsPresentation->BoneSpaceTransforms.IsValidIndex(Thumb) && ArmsPresentation->BoneSpaceTransforms.IsValidIndex(Next) && AnimThumb!=INDEX_NONE)
				{
					const FName Parent=Skeleton.GetBoneName(Skeleton.GetParentIndex(AnimThumb));
					const FQuat ParentInHand=Source->GetSocketTransform(Parent,RTS_Component).GetRelativeTransform(Source->GetSocketTransform(TEXT("hand_l"),RTS_Component)).GetRotation();
					FTransform& Local=ArmsPresentation->BoneSpaceTransforms[Thumb];
					const FVector Direction=ParentInHand.RotateVector(Local.GetRotation().RotateVector(ArmsPresentation->BoneSpaceTransforms[Next].GetLocation())).GetSafeNormal();
					const FQuat Close=ParentInHand.Inverse()*FQuat::FindBetweenNormals(Direction,FVector(1,0,-.08f).GetSafeNormal())*ParentInHand;
					const float P=CurrentWeapon->GetReloadProgress();
					const float Grip=FMath::SmoothStep(.65f,.74f,P)*(1.0f-FMath::SmoothStep(.90f,.99f,P));
					Local.SetRotation(FQuat::Slerp(Local.GetRotation(),Close*Local.GetRotation(),Grip*Weight).GetNormalized());
				}
			}
		}
		const FTransform HandWorld=Source->GetSocketTransform(TEXT("hand_l"));
		const FVector PalmOffset=CurrentWeapon->GetWeaponProfile()==EShooterWeaponProfile::Rifle ? FVector(10,-2.6f,0) : bGripPoseReady ? HeldPalmOffsets[0] : HandWorld.InverseTransformPosition(FMath::Lerp(HandWorld.GetLocation(),Source->GetSocketLocation(TEXT("middle_01_l")),0.65f));
		const FQuat HandRotation=FQuat::Slerp(LeftHand.GetRotation(),Source->GetComponentQuat().Inverse()*DesiredHandWorld,Weight).GetNormalized();
		const FVector Wrist=Source->GetComponentTransform().InverseTransformPosition(PalmTarget)-HandRotation.RotateVector(PalmOffset);
		LeftHand.SetLocation(FMath::Lerp(LeftHand.GetLocation(),Wrist,Weight));
		LeftHand.SetRotation(HandRotation);
	}
	// The first-person mesh contains forearms and hands only. Keep each elbow
	// below the view, preserving the forearm's length and the gripping wrist.
	// Full-body shoulder animation must not swing a forearm across the camera.
	const FTransform Eye=GetFirstPersonCameraComponent()->GetComponentTransform();
	for (bool bLeft : {true,false})
	{
		const int32 Side=bLeft ? 0 : 1;
		const FName LowerName=bLeft ? TEXT("lowerarm_l") : TEXT("lowerarm_r");
		const FName HandName=bLeft ? TEXT("hand_l") : TEXT("hand_r");
		if (ArmsPresentation->GetBoneIndex(LowerName)==INDEX_NONE || ArmsPresentation->GetBoneIndex(HandName)==INDEX_NONE) { continue; }
		FTransform Lower=Source->GetSocketTransform(LowerName).GetRelativeTransform(Display);
		const FTransform OriginalHand=Source->GetSocketTransform(HandName,RTS_Component);
		FTransform Hand=bLeft ? LeftHand : bGripPoseReady ? (HeldHandGrips[1]*Gun).GetRelativeTransform(Source->GetComponentTransform()) : OriginalHand;
		if (!bLeft && SprintWeight>0.001f && !bReloadTarget)
		{
			const FTransform Grip=(SprintRightHandGrip*Gun).GetRelativeTransform(Source->GetComponentTransform());
			FTransform Held; Held.Blend(Hand,Grip,SprintWeight); Hand=Held;
		}
		const float Length=bGripPoseReady ? HeldForearmLengths[Side] : FVector::Distance(Source->GetSocketLocation(LowerName),Source->GetSocketLocation(HandName));
		const FTransform HandWorld=Hand*Source->GetComponentTransform();
		const FVector WristCamera=Eye.InverseTransformPosition(HandWorld.GetLocation());
		const FVector HintCamera(8,bLeft ? -22 : 22,-34);
		FVector ElbowDirection=HintCamera-WristCamera;
		ElbowDirection.X=FMath::Clamp(ElbowDirection.X,-24.0f,-8.0f);
		ElbowDirection.Y=FMath::Clamp(ElbowDirection.Y,-20.0f,20.0f);
		ElbowDirection.Z=FMath::Min(ElbowDirection.Z,-20.0f);
		const FVector DesiredElbow=WristCamera+ElbowDirection.GetSafeNormal()*Length;
		SmoothedElbowsCamera[Side]=bElbowsReady ? FMath::VInterpTo(SmoothedElbowsCamera[Side],DesiredElbow,FMath::Min(DeltaSeconds,.1f),16) : DesiredElbow;
		const FVector ElbowCamera=WristCamera+(SmoothedElbowsCamera[Side]-WristCamera).GetSafeNormal()*Length;
		const FVector NewElbowWorld=Eye.TransformPosition(ElbowCamera);
		Lower.SetLocation(Display.InverseTransformPosition(NewElbowWorld));
		if (bGripPoseReady)
		{
			// Preserve the held forearm's axial orientation. Reusing the animated
			// lower-arm twist every frame caused the apparent spinning/trembling.
			const FVector ReferenceDirection=Eye.GetRotation().RotateVector(HeldForearmAxes[Side]);
			const FQuat Rotation=FQuat::FindBetweenNormals(ReferenceDirection,(HandWorld.GetLocation()-NewElbowWorld).GetSafeNormal())*Eye.GetRotation()*HeldForearmRotations[Side];
			const FQuat TargetCamera=(Eye.GetRotation().Inverse()*Rotation).GetNormalized();
			if (bElbowsReady)
			{
				const FVector Axis=Eye.InverseTransformVectorNoScale((HandWorld.GetLocation()-NewElbowWorld).GetSafeNormal());
				const FQuat Aligned=(FQuat::FindBetweenNormals(SmoothedForearmsCamera[Side].RotateVector(ForearmLocalAxes[Side]),Axis)*SmoothedForearmsCamera[Side]).GetNormalized();
				const float Angle=Aligned.AngularDistance(TargetCamera);
				const float Blend=FMath::Min(1-FMath::Exp(-16*DeltaSeconds),FMath::DegreesToRadians(160*DeltaSeconds)/FMath::Max(Angle,.0001f));
				SmoothedForearmsCamera[Side]=FQuat::Slerp(Aligned,TargetCamera,Blend).GetNormalized();
			}
			else { SmoothedForearmsCamera[Side]=TargetCamera; }
			Lower.SetRotation((Display.GetRotation().Inverse()*Eye.GetRotation()*SmoothedForearmsCamera[Side]).GetNormalized());
		}
		else
		{
			const FVector OriginalDirection=(OriginalHand.GetLocation()-Source->GetSocketTransform(LowerName,RTS_Component).GetLocation()).GetSafeNormal();
			const FVector DesiredDirection=Source->GetComponentTransform().InverseTransformVectorNoScale((HandWorld.GetLocation()-NewElbowWorld).GetSafeNormal());
			const FQuat Delta=FQuat::FindBetweenNormals(OriginalDirection,DesiredDirection);
			Lower.SetRotation((Display.GetRotation().Inverse()*Source->GetComponentQuat()*Delta*Source->GetSocketTransform(LowerName,RTS_Component).GetRotation()).GetNormalized());
		}
		ArmsPresentation->SetBoneTransformByName(LowerName,Lower,EBoneSpaces::ComponentSpace);
		ArmsPresentation->SetBoneTransformByName(HandName,HandWorld.GetRelativeTransform(Display),EBoneSpaces::ComponentSpace);
	}
	bElbowsReady=true;
	ArmsPresentation->RefreshBoneTransforms();
}

void AShooterCharacter::CaptureGripPose()
{
	USkeletalMeshComponent* Source=GetFirstPersonMesh();
	const FTransform Gun=CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform();
	const FQuat EyeRotation=GetFirstPersonCameraComponent()->GetComponentQuat();
	HeldFingerRotations.Reset();
	for (int32 I=0; I<2; ++I)
	{
		const TCHAR* Side=I==0 ? TEXT("l") : TEXT("r");
		const FTransform Hand=Source->GetSocketTransform(FName(*FString::Printf(TEXT("hand_%s"),Side)));
		const FTransform Lower=Source->GetSocketTransform(FName(*FString::Printf(TEXT("lowerarm_%s"),Side)));
		HeldHandGrips[I]=Hand.GetRelativeTransform(Gun);
		HeldForearmLengths[I]=FVector::Distance(Hand.GetLocation(),Lower.GetLocation());
		// The elbow-to-wrist solve bends a rigid forearm. Hand pronation during
		// reload must not drag its axial twist back and forth through the sleeve.
		HeldForearmRotations[I]=(EyeRotation.Inverse()*Lower.GetRotation()).GetNormalized();
		HeldForearmAxes[I]=EyeRotation.Inverse().RotateVector((Hand.GetLocation()-Lower.GetLocation()).GetSafeNormal());
		ForearmLocalAxes[I]=Lower.GetRotation().Inverse().RotateVector((Hand.GetLocation()-Lower.GetLocation()).GetSafeNormal());
		HeldPalmOffsets[I]=Hand.InverseTransformPosition(FMath::Lerp(Hand.GetLocation(),Source->GetSocketLocation(FName(*FString::Printf(TEXT("middle_01_%s"),Side))),.65f));
		for (const TCHAR* Finger : {TEXT("index"),TEXT("middle"),TEXT("ring"),TEXT("pinky"),TEXT("thumb")})
		{
			for (int32 Joint=1; Joint<=3; ++Joint)
			{
				const FName Bone(*FString::Printf(TEXT("%s_0%d_%s"),Finger,Joint,Side));
				const int32 BoneIndex=Source->GetBoneIndex(Bone);
				if (Source->GetBoneSpaceTransforms().IsValidIndex(BoneIndex)) { HeldFingerRotations.Add(Bone,Source->GetBoneSpaceTransforms()[BoneIndex].GetRotation()); }
			}
		}
	}
	bGripPoseReady=true;
	bElbowsReady=false;
}

void AShooterCharacter::EndPlay(EEndPlayReason::Type EndPlayReason)
{
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->UnregisterPhaseActor(this); }
	Super::EndPlay(EndPlayReason);

	// clear the respawn timer
	GetWorld()->GetTimerManager().ClearTimer(RespawnTimer);
	GetWorld()->GetTimerManager().ClearTimer(WeaponSwitchTimer);
	GetWorld()->GetTimerManager().ClearTimer(TransportWeaponTimer);
}

void AShooterCharacter::SetupPlayerInputComponent(UInputComponent* PlayerInputComponent)
{
	// base class handles move, aim and jump inputs
	Super::SetupPlayerInputComponent(PlayerInputComponent);
	PlayerInputComponent->BindKey(EKeys::V,IE_Pressed,this,&AShooterCharacter::DoToggleHoverBike);

	// Set up action bindings
	if (UEnhancedInputComponent* EnhancedInputComponent = Cast<UEnhancedInputComponent>(PlayerInputComponent))
	{
		// Firing
		EnhancedInputComponent->BindAction(FireAction, ETriggerEvent::Started, this, &AShooterCharacter::DoStartFiring);
		EnhancedInputComponent->BindAction(FireAction, ETriggerEvent::Completed, this, &AShooterCharacter::DoStopFiring);
		EnhancedInputComponent->BindAction(FireAction, ETriggerEvent::Canceled, this, &AShooterCharacter::DoStopFiring);

		// Switch weapon
		EnhancedInputComponent->BindAction(SwitchWeaponAction, ETriggerEvent::Triggered, this, &AShooterCharacter::DoSwitchWeapon);
	}
	PlayerInputComponent->BindKey(EKeys::R, IE_Pressed, this, &AShooterCharacter::DoReload);
	PlayerInputComponent->BindKey(EKeys::Gamepad_FaceButton_Left, IE_Pressed, this, &AShooterCharacter::DoReload);
	PlayerInputComponent->BindKey(EKeys::RightMouseButton, IE_Pressed, this, &AShooterCharacter::DoStartAiming);
	PlayerInputComponent->BindKey(EKeys::RightMouseButton, IE_Released, this, &AShooterCharacter::DoStopAiming);
	PlayerInputComponent->BindKey(EKeys::Gamepad_LeftTrigger, IE_Pressed, this, &AShooterCharacter::DoStartAiming);
	PlayerInputComponent->BindKey(EKeys::Gamepad_LeftTrigger, IE_Released, this, &AShooterCharacter::DoStopAiming);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Pressed, this, &AShooterCharacter::DoStartSprinting);
	PlayerInputComponent->BindKey(EKeys::LeftShift, IE_Released, this, &AShooterCharacter::DoStopSprinting);
	PlayerInputComponent->BindKey(EKeys::RightShift, IE_Pressed, this, &AShooterCharacter::DoStartSprinting);
	PlayerInputComponent->BindKey(EKeys::RightShift, IE_Released, this, &AShooterCharacter::DoStopSprinting);
	PlayerInputComponent->BindKey(EKeys::Gamepad_LeftThumbstick, IE_Pressed, this, &AShooterCharacter::DoStartSprinting);
	PlayerInputComponent->BindKey(EKeys::Gamepad_LeftThumbstick, IE_Released, this, &AShooterCharacter::DoStopSprinting);
	PlayerInputComponent->BindKey(EKeys::One, IE_Pressed, this, &AShooterCharacter::SelectFirstWeapon);
	PlayerInputComponent->BindKey(EKeys::Two, IE_Pressed, this, &AShooterCharacter::SelectSecondWeapon);
	PlayerInputComponent->BindKey(EKeys::Three, IE_Pressed, this, &AShooterCharacter::SelectThirdWeapon);

}

float AShooterCharacter::TakeDamage(float Damage, struct FDamageEvent const& DamageEvent, AController* EventInstigator, AActor* DamageCauser)
{
	if (!HasAuthority() || !CanBeDamaged() || Damage<=0.0f) { return 0.0f; }
	if (const auto* PC=Cast<AShooterPlayerController>(Controller);PC && PC->bRegionTravelPending) { return 0; }
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->CanInteract(DamageCauser ? DamageCauser : EventInstigator ? EventInstigator->GetPawn() : nullptr,this)) { return 0; }
	// ignore if already dead
	if (CurrentHP <= 0.0f)
	{
		return 0.0f;
	}

	// Reduce HP
	const float Applied=FMath::Min(Damage,CurrentHP);
	CurrentHP -= Applied;
	LastHealthDamageTime=GetWorld()->GetTimeSeconds();
	++HealthDamageEvents;

	// Have we depleted HP?
	if (CurrentHP <= 0.0f)
	{
		Die();
	}

	// update the HUD
	OnDamaged.Broadcast(FMath::Max(0.0f, CurrentHP / MaxHP));

	ForceNetUpdate();
	return Applied;
}

void AShooterCharacter::OnRep_CurrentHP()
{
	if (CurrentHP<=0 && !bDeathPresented) { Die(); }
	OnDamaged.Broadcast(FMath::Clamp(CurrentHP/FMath::Max(MaxHP,1.0f),0.0f,1.0f));
}

void AShooterCharacter::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AShooterCharacter,CurrentHP);
	DOREPLIFETIME(AShooterCharacter,MaxHP);
	DOREPLIFETIME_CONDITION(AShooterCharacter,OwnedWeapons,COND_OwnerOnly);
	DOREPLIFETIME(AShooterCharacter,CurrentWeapon);
	DOREPLIFETIME(AShooterCharacter,bSwitchingWeapons);
	DOREPLIFETIME(AShooterCharacter,bDrawingWeapon);
	DOREPLIFETIME(AShooterCharacter,SwitchPhaseStartTime);
	DOREPLIFETIME(AShooterCharacter,MotionState);
}

float AShooterCharacter::GetCombatTime() const
{
	return GetWorld()->GetGameState() ? GetWorld()->GetGameState()->GetServerWorldTimeSeconds() : GetWorld()->GetTimeSeconds();
}
void AShooterCharacter::OnRep_Inventory()
{
	if (!CurrentWeapon || !CurrentWeapon->InitializeOwner() || PresentedWeapon.Get()==CurrentWeapon) { return; }
	if (AShooterWeapon* Old=PresentedWeapon.Get()) { Old->DeactivateWeapon(); }
	PresentedWeapon=CurrentWeapon;CurrentWeapon->ActivateWeapon(PlayerTag);
}
void AShooterCharacter::OnRep_PlayerState()
{
	Super::OnRep_PlayerState();if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->MarkPhaseDirty(); }
}
void AShooterCharacter::UnPossessed()
{
	Super::UnPossessed();GetFirstPersonMesh()->SetAnimInstanceClass(nullptr);
}
bool AShooterCharacter::IsNetRelevantFor(const AActor* RealViewer,const AActor* ViewTarget,const FVector& SrcLocation) const
{
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->IsVisibleTo(this,RealViewer)) { return false; }
	return Super::IsNetRelevantFor(RealViewer,ViewTarget,SrcLocation);
}
void AShooterCharacter::OnRep_SwitchState()
{
	if (bSwitchingWeapons && !bDrawingWeapon && !bSwitchPresentationApplied && CurrentWeapon)
	{
		SwitchWeaponCameraTransform=CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform().GetRelativeTransform(GetFirstPersonCameraComponent()->GetComponentTransform());
		bSprintSwitchCarry=bSprintHeld && (bSprintPresentationActive || SprintBlend>.5f);StopSprintAnimation();
		bSwitchPresentationApplied=true;
	}
	if (!bSwitchingWeapons) { bSwitchPresentationApplied=false;bSprintSwitchCarry=false; }
}
void AShooterCharacter::ApplyRemoteView(FRotator View)
{
	if (!Controller || View.ContainsNaN()) { return; }
	Controller->SetControlRotation(FRotator(FMath::Clamp(FRotator::NormalizeAxis(View.Pitch),-89.0f,89.0f),FRotator::NormalizeAxis(View.Yaw),0));
}
void AShooterCharacter::ServerSetTrigger_Implementation(bool Held,FRotator View) { if (!HasAuthority()) { return; }ApplyRemoteView(View);if (Held) { DoStartFiring(); } else { DoStopFiring(); } }
void AShooterCharacter::ServerRequestReload_Implementation() { if (HasAuthority()) { DoReload(); } }
void AShooterCharacter::ServerEquipSlot_Implementation(int32 Slot) { if (HasAuthority()) { DoEquipWeaponSlot(Slot); } }
void AShooterCharacter::ServerSetAim_Implementation(bool Held,FRotator View) { if (!HasAuthority()) { return; }ApplyRemoteView(View);if (Held) { DoStartAiming(); } else { DoStopAiming(); } }
void AShooterCharacter::ServerSetSprint_Implementation(bool Held) { if (!HasAuthority()) { return; }if (Held) { DoStartSprinting(); } else { DoStopSprinting(); } }
void AShooterCharacter::ServerUpdateAim_Implementation(FRotator View) { if (HasAuthority() && !IsDead()) { ApplyRemoteView(View); } }
void AShooterCharacter::ClientConfirmHit_Implementation(float Damage,bool Killed,FVector_NetQuantize Location,bool Headshot) { if (IsLocallyControlled()) { ConfirmWeaponHit(Damage,Killed,Location,Headshot); } }

void AShooterCharacter::DoAim(float Yaw, float Pitch)
{
	// only route inputs if the character is not dead
	if (!IsDead())
	{
		const float AimSensitivity = FMath::Lerp(1.0f, 0.68f, AimBlend);
		SwayYaw = FMath::Clamp(SwayYaw-Yaw*0.18f,-1.2f,1.2f);
		SwayPitch = FMath::Clamp(SwayPitch+Pitch*0.14f,-0.9f,0.9f);
		Super::DoAim(Yaw * AimSensitivity, Pitch * AimSensitivity);
	}
}

void AShooterCharacter::DoMove(float Right, float Forward)
{
	// only route inputs if the character is not dead
	if (!IsDead())
	{
		ForwardMoveInput = Forward;
		if (IsHoverBikeMounted() && Controller)
		{
			const FRotationMatrix Basis(FRotator(0,Controller->GetControlRotation().Yaw,0));
			AddMovementInput(Basis.GetUnitAxis(EAxis::X),Forward);AddMovementInput(Basis.GetUnitAxis(EAxis::Y),Right*.7f);return;
		}
		Super::DoMove(Right, Forward);
	}
}

void AShooterCharacter::DoJumpStart()
{
	if (IsHoverBikeMounted()) { return; }
	// only route inputs if the character is not dead
	if (!IsDead())
	{
		Super::DoJumpStart();
	}
}

void AShooterCharacter::DoJumpEnd()
{
	// only route inputs if the character is not dead
	if (!IsDead())
	{
		Super::DoJumpEnd();
	}
}

void AShooterCharacter::DoStartFiring()
{
	if (!IsWeaponInputReady()) { return; }
	bWantsToFire = true;
	if (!HasAuthority()) { StopSprintAnimation();ServerSetTrigger(true,Controller ? Controller->GetControlRotation() : GetActorRotation());return; }
	if (bSwitchingWeapons) { return; }
	// fire the current weapon
	if (CurrentWeapon && !IsDead())
	{
		StopSprintAnimation();
		if (SprintBlend>.01f) { SprintFireReadyTime=GetWorld()->GetTimeSeconds()+.14f;return; }
		CurrentWeapon->StartFiring();
	}
}

void AShooterCharacter::DoStopFiring()
{
	if (!HasAuthority()) { ServerSetTrigger(false,Controller ? Controller->GetControlRotation() : GetActorRotation()); }
	bWantsToFire = false;
	SprintFireReadyTime=-1;
	// stop firing the current weapon
	if (CurrentWeapon && !IsDead())
	{
		CurrentWeapon->StopFiring();
	}
}

void AShooterCharacter::DoReload()
{
	if (!HasAuthority()) { bAimHeld=false;ServerRequestReload();return; }
	if (IsWeaponInputReady() && CurrentWeapon && !IsDead() && !bSwitchingWeapons) { CurrentWeapon->StartReload(); }
}

void AShooterCharacter::DoStartAiming() { if (IsWeaponInputReady() && !IsDead() && !PendingReloadWeapon.IsValid() && !bSwitchingWeapons && CurrentWeapon && !CurrentWeapon->IsReloading()) { bAimHeld = true;if (!HasAuthority()) { ServerSetAim(true,Controller->GetControlRotation()); } } }
void AShooterCharacter::DoStopAiming() { bAimHeld = false;if (!HasAuthority()) { ServerSetAim(false,Controller ? Controller->GetControlRotation() : GetActorRotation()); } }
void AShooterCharacter::DoStartSprinting() { if (IsHoverBikeMounted()) { HoverBike->SetBoostHeld(true);return; } if (!IsDead()) { bSprintHeld = true;if (!HasAuthority()) { ServerSetSprint(true); } } }
void AShooterCharacter::DoStopSprinting() { if (IsHoverBikeMounted()) { HoverBike->SetBoostHeld(false); } bSprintHeld = false;if (!HasAuthority()) { ServerSetSprint(false); } }

bool AShooterCharacter::IsHoverBikeMounted() const { return HoverBike && HoverBike->IsMounted(); }
bool AShooterCharacter::IsWeaponInputReady() const
{
	const auto* PC=Cast<AShooterPlayerController>(Controller);
	return (!PC || !PC->bRegionTravelPending) && !IsHoverBikeMounted() && (!GetWorld() || GetWorld()->GetTimeSeconds()>=TransportWeaponReadyTime);
}

bool AShooterCharacter::CaptureRegionState(FFGRegionTravelState& Out) const
{
	if (!HasAuthority() || IsDead() || OwnedWeapons.Num()!=3 || !CurrentWeapon) { return false; }
	Out.Health=CurrentHP;Out.Slot=OwnedWeapons.Find(CurrentWeapon);
	Out.RecoveryDelay=FMath::Max(0.0f,LastHealthDamageTime+HealthRecoveryDelay-GetWorld()->GetTimeSeconds());
	if (const auto* PC=Cast<AShooterPlayerController>(Controller)) { Out.PlayerId=PC->SessionPlayerId; }
	for (const AShooterWeapon* Weapon:OwnedWeapons)
	{
		if (!IsValid(Weapon)) { return false; }Out.Ammo.Add(Weapon->GetBulletCount());Out.Profiles.Add(int32(Weapon->GetWeaponProfile()));
	}
	return Out.Slot!=INDEX_NONE;
}
bool AShooterCharacter::RestoreRegionState(const FFGRegionTravelState& State)
{
	if (!HasAuthority() || State.Health<=0 || !FMath::IsFinite(State.Health) || State.Ammo.Num()!=OwnedWeapons.Num() || State.Profiles.Num()!=OwnedWeapons.Num() || !OwnedWeapons.IsValidIndex(State.Slot)) { return false; }
	for (int32 I=0;I<OwnedWeapons.Num();++I) { if (!IsValid(OwnedWeapons[I]) || int32(OwnedWeapons[I]->GetWeaponProfile())!=State.Profiles[I]) { return false; } }
	for (int32 I=0;I<OwnedWeapons.Num();++I) { OwnedWeapons[I]->DeactivateWeapon();OwnedWeapons[I]->RestoreMagazine(State.Ammo[I]); }
	bSwitchingWeapons=false;bDrawingWeapon=false;PendingWeaponSlot=INDEX_NONE;PendingReloadWeapon.Reset();bWantsToFire=false;
	CurrentWeapon=OwnedWeapons[State.Slot];CurrentWeapon->ActivateWeapon(PlayerTag);
	CurrentHP=FMath::Min(State.Health,MaxHP);
	LastHealthDamageTime=GetWorld()->GetTimeSeconds()-HealthRecoveryDelay+FMath::Clamp(State.RecoveryDelay,0.0f,HealthRecoveryDelay);
	OnRep_CurrentHP();ForceNetUpdate();return true;
}
void AShooterCharacter::DoToggleHoverBike()
{
	if (AShooterPlayerController* PC=Cast<AShooterPlayerController>(Controller);PC && PC->IsWorldMapOpen()) { return; }
	if (HoverBike && !IsDead()) { HoverBike->ToggleMount(); }
}
void AShooterCharacter::HandleHoverBikePresentation(bool Mounted)
{
	DoStopFiring();bAimHeld=false;PendingReloadWeapon.Reset();bSprintHeld=false;StopSprintAnimation();
	bSprintSwitchCarry=false;
	SprintBlend=0;MovementBlend=0;WeaponKick=0;WeaponKickVelocity=0;CameraPunch=0;AirCarryOffset=0;AirCarryVelocity=0;SwayYaw=0;SwayPitch=0;SprintFireReadyTime=-1;
	GetCharacterMovement()->MaxWalkSpeed=BaseWalkSpeed;
	GetMesh()->SetVisibility(!Mounted,false);ArmsPresentation->SetVisibility(false);
	if (CurrentWeapon) { CurrentWeapon->SetActorHiddenInGame(true); }
	GetWorldTimerManager().ClearTimer(TransportWeaponTimer);
	TransportWeaponReadyTime=Mounted ? -1 : GetWorld()->GetTimeSeconds()+.3f;
	if (!Mounted) { GetWorldTimerManager().SetTimer(TransportWeaponTimer,this,&AShooterCharacter::FinishTransportTransition,.3f,false); }
	GetFirstPersonCameraComponent()->ClearAdditiveOffset();GetFirstPersonCameraComponent()->SetFieldOfView(BaseFieldOfView);
}
void AShooterCharacter::FinishTransportTransition()
{
	if (IsDead() || IsHoverBikeMounted()) { return; }
	ArmsPresentation->SetVisibility(IsLocallyControlled());
	if (CurrentWeapon) { CurrentWeapon->SetActorHiddenInGame(false); }
}

void AShooterCharacter::DoSwitchWeapon()
{
	if (OwnedWeapons.Num() > 1)
	{
		DoEquipWeaponSlot((OwnedWeapons.Find(CurrentWeapon) + 1) % OwnedWeapons.Num());
	}
}

void AShooterCharacter::DoEquipWeaponSlot(int32 SlotIndex)
{
	if (!IsWeaponInputReady()) { return; }
	if (!HasAuthority()) { if (OwnedWeapons.IsValidIndex(SlotIndex) && !IsDead()) { ServerEquipSlot(SlotIndex); } return; }
	if (IsDead() || !OwnedWeapons.IsValidIndex(SlotIndex) || !IsValid(OwnedWeapons[SlotIndex])) { return; }
	if (bSwitchingWeapons) { PendingWeaponSlot = SlotIndex; return; }
	if (CurrentWeapon == OwnedWeapons[SlotIndex]) { return; }
	PendingReloadWeapon.Reset();
	if (!bWeaponLoadoutReady || !CurrentWeapon)
	{
		if (IsValid(CurrentWeapon)) { CurrentWeapon->DeactivateWeapon(); }
		CurrentWeapon = OwnedWeapons[SlotIndex];
		CurrentWeapon->ActivateWeapon(PlayerTag);
		return;
	}
	PendingWeaponSlot = SlotIndex;
	SwitchWeaponCameraTransform = CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform().GetRelativeTransform(GetFirstPersonCameraComponent()->GetComponentTransform());
	bSwitchingWeapons = true;
	bDrawingWeapon = false;
	SwitchPhaseStartTime = GetCombatTime();
	CurrentWeapon->StopFiring();
	CurrentWeapon->CancelReload();
	bSprintSwitchCarry=bSprintHeld && (bSprintPresentationActive || SprintBlend>.5f);
	StopSprintAnimation();
	// No reverse equip montage: lower the paired hands/gun in view space.
	GetWorldTimerManager().SetTimer(WeaponSwitchTimer,this,&AShooterCharacter::CommitWeaponSwitch,WeaponStowDuration,false);
	ForceNetUpdate();
}

void AShooterCharacter::CommitWeaponSwitch()
{
	if (IsDead()) { FinishWeaponSwitch(); return; }
	const int32 Slot = PendingWeaponSlot;
	PendingWeaponSlot = INDEX_NONE;
	if (OwnedWeapons.IsValidIndex(Slot) && IsValid(OwnedWeapons[Slot]) && CurrentWeapon != OwnedWeapons[Slot])
	{
		if (CurrentWeapon) { CurrentWeapon->DeactivateWeapon(); }
		CurrentWeapon = OwnedWeapons[Slot];
		CurrentWeapon->ActivateWeapon(PlayerTag);
	}
	bDrawingWeapon = true;
	SwitchPhaseStartTime = GetCombatTime();ForceNetUpdate();
	GetWorldTimerManager().SetTimer(WeaponSwitchTimer,this,&AShooterCharacter::FinishWeaponSwitch,WeaponDrawDuration,false);
}

void AShooterCharacter::FinishWeaponSwitch()
{
	bSwitchingWeapons = false;
	bDrawingWeapon = false;
	bSprintSwitchCarry=false;
	ForceNetUpdate();
	if (IsDead()) { PendingWeaponSlot = INDEX_NONE; return; }
	const int32 Queued = PendingWeaponSlot;
	PendingWeaponSlot = INDEX_NONE;
	if (OwnedWeapons.IsValidIndex(Queued) && CurrentWeapon != OwnedWeapons[Queued]) { DoEquipWeaponSlot(Queued); }
	else if (bWantsToFire) { DoStartFiring(); }
}

void AShooterCharacter::AttachWeaponMeshes(AShooterWeapon* Weapon)
{
	const FAttachmentTransformRules AttachmentRule(EAttachmentRule::SnapToTarget, false);

	// attach the weapon actor
	Weapon->AttachToActor(this, AttachmentRule);

	// attach the weapon meshes
	Weapon->GetFirstPersonMesh()->AttachToComponent(GetFirstPersonMesh(), AttachmentRule, FirstPersonWeaponSocket);
	Weapon->GetThirdPersonMesh()->AttachToComponent(ThirdPersonPresentation, AttachmentRule, ThirdPersonWeaponSocket);
	
}

void AShooterCharacter::PlayFiringMontage(UAnimMontage* Montage)
{
	// The small paired viewmodel spring is the firing motion. Restarting the
	// full template montage on every automatic shot exaggerated the rifle kick.
}

void AShooterCharacter::AddWeaponRecoil(float Recoil)
{
	if (!IsLocallyControlled() || !CurrentWeapon) { return; }
	const float Strength = FeedbackIntensity * FMath::Lerp(1.0f, 0.62f, AimBlend);
	const EShooterWeaponProfile Profile=CurrentWeapon->GetWeaponProfile();
	const float Weight=Profile==EShooterWeaponProfile::Rifle ? 1.0f : Profile==EShooterWeaponProfile::Pistol ? 1.3f : 1.65f;
	WeaponKick = FMath::Min(WeaponKick+2.2f*Strength*Weight,3.8f);
	WeaponKickVelocity += 6.0f*Strength;
	CameraPunch = FMath::Min(CameraPunch+0.8f*Strength*Weight,1.0f);
	ShotBloom = FMath::Min(ShotBloom+3.8f*Weight,14.0f);
	// Actual aim climb is deliberately smaller than the presentation kick.
	// The player's mouse input always remains authoritative over their view.
	if (Controller)
	{
		FRotator View = Controller->GetControlRotation();
		const float AimRise=Profile==EShooterWeaponProfile::Rifle ? .66f : Profile==EShooterWeaponProfile::Pistol ? 1.10f : 1.60f;
		View.Pitch=FMath::Clamp(FRotator::NormalizeAxis(View.Pitch)+AimRise*Strength*CameraRecoilScale,-89.0f,89.0f);
		++FeedbackShotIndex;
		// Small alternating aim drift, applied only once per confirmed shot.
		const float LateralKick=Profile==EShooterWeaponProfile::Rifle ? .14f : Profile==EShooterWeaponProfile::Pistol ? .12f : .10f;
		View.Yaw += FMath::Sin(FeedbackShotIndex*2.4f)*LateralKick*Strength*CameraRecoilScale;
		Controller->SetControlRotation(View);
	}
}

void AShooterCharacter::ConfirmWeaponHit(float Damage, bool bKilled, const FVector& HitLocation, bool bHeadshot)
{
	if (HasAuthority() && !IsLocallyControlled()) { ClientConfirmHit(Damage,bKilled,HitLocation,bHeadshot);return; }
	if (!IsLocallyControlled()) { return; }
	HitFeedbackRemaining = bHeadshot ? 0.35f : bKilled ? 0.28f : 0.16f;
	LastConfirmedDamage = Damage;
	bLastHitKilled = bKilled;
	bLastHitHeadshot = bHeadshot;
	USoundBase* Sound = bHeadshot ? HeadshotConfirmSound : bKilled ? KillConfirmSound : HitConfirmSound;
	if (Sound) { UGameplayStatics::PlaySound2D(this,Sound,bHeadshot ? 0.72f : bKilled ? 0.75f : 0.52f); }
}

bool AShooterCharacter::PrepareReload(AShooterWeapon* Weapon)
{
	if (IsHoverBikeMounted()) { return false; }
	if (Weapon!=CurrentWeapon || IsDead() || bSwitchingWeapons) { return false; }
	bAimHeld=false;
	StopSprintAnimation();
	if (AimBlend>.025f)
	{
		PendingReloadWeapon=Weapon;
		return false;
	}
	PendingReloadWeapon.Reset();
	return true;
}

void AShooterCharacter::PlayReloadAnimation(UAnimSequenceBase* Animation, float Duration)
{
	StopSprintAnimation();
	if (CurrentWeapon && IsLocallyControlled())
	{
		ReloadWeaponCameraTransform = bHeldPoseReady ? HeldWeaponCameraTransform : CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform().GetRelativeTransform(GetFirstPersonCameraComponent()->GetComponentTransform());
		ReloadPoseStartTime = GetWorld()->GetTimeSeconds()-CurrentWeapon->GetReloadProgress()*Duration;
		ReloadPoseDuration = Duration;
		if (!bHeldPoseReady) { HeldWeaponCameraTransform=ReloadWeaponCameraTransform; bHeldPoseReady=true; }
		// The left arm is solved against the actual magazine/slide/chamber.
		// No full-body third-person reload montage is forced onto the viewmodel.
	}
}

void AShooterCharacter::StopReloadAnimation()
{
	if (ActiveReloadMontage)
	{
		if (UAnimInstance* Anim = GetFirstPersonMesh()->GetAnimInstance()) { Anim->Montage_Stop(0.08f, ActiveReloadMontage); }
		ActiveReloadMontage = nullptr;
	}
}

void AShooterCharacter::UpdateSprintAnimation(bool bSprinting)
{
	if (!bSprinting) { StopSprintAnimation(); return; }
	if (bSprintPresentationActive || !CurrentWeapon) { return; }
	bSprintPresentationActive=true;
	SprintWeaponCameraTransform=bHeldPoseReady ? HeldWeaponCameraTransform : CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform().GetRelativeTransform(GetFirstPersonCameraComponent()->GetComponentTransform());
	SprintCarryCameraTransform=SprintWeaponCameraTransform;
	if (UAnimSequence* Jog=Cast<UAnimSequence>(CurrentWeapon->GetSprintAnimation()); Jog && Jog->GetSkeleton())
	{
		// Retain the original jog's carry posture, with only a small portion of
		// its cyclic swing. Low-pass filtering alone left a large side-to-side arc.
		USkeletalMeshComponent* Source=GetFirstPersonMesh();
		const FReferenceSkeleton& Skeleton=Jog->GetSkeleton()->GetReferenceSkeleton();
		const FTransform SocketInHand=Source->GetSocketTransform(FirstPersonWeaponSocket,RTS_Component).GetRelativeTransform(Source->GetSocketTransform(TEXT("hand_r"),RTS_Component));
		const FTransform RawCamera=(FirstPersonRestTransform*Source->GetAttachParent()->GetComponentTransform()).GetRelativeTransform(GetFirstPersonCameraComponent()->GetComponentTransform());
		FVector MeanPosition=FVector::ZeroVector;
		FQuat MeanRotation=FQuat::Identity;
		for (int32 Sample=0;Sample<12;++Sample)
		{
			FTransform Hand=FTransform::Identity;
			for (int32 I=Skeleton.FindBoneIndex(TEXT("hand_r"));I!=INDEX_NONE;I=Skeleton.GetParentIndex(I))
			{
				FTransform Local;
				Jog->GetBoneTransform(Local,FSkeletonPoseBoneIndex(I),FAnimExtractContext(Jog->GetPlayLength()*Sample/12.0),false);
				Hand=Hand*Local;
			}
			const FTransform Carry=SocketInHand*Hand*RawCamera;
			MeanPosition+=Carry.GetLocation()/12;
			MeanRotation=Sample==0 ? Carry.GetRotation() : FQuat::Slerp(MeanRotation,Carry.GetRotation(),1.0f/(Sample+1)).GetNormalized();
		}
		SprintCarryCameraTransform=FTransform(MeanRotation,MeanPosition,SprintWeaponCameraTransform.GetScale3D());
	}
	SmoothedSprintRotationCamera=SprintWeaponCameraTransform.GetRotation();
	SprintLeftHandGrip=bGripPoseReady ? HeldHandGrips[0] : GetFirstPersonMesh()->GetSocketTransform(TEXT("hand_l")).GetRelativeTransform(CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform());
	SprintRightHandGrip=bGripPoseReady ? HeldHandGrips[1] : GetFirstPersonMesh()->GetSocketTransform(TEXT("hand_r")).GetRelativeTransform(CurrentWeapon->GetFirstPersonMesh()->GetComponentTransform());
	SprintFingerRotations.Reset();
	for (const TCHAR* Side : {TEXT("l"),TEXT("r")})
	{
		for (const TCHAR* Finger : {TEXT("index"),TEXT("middle"),TEXT("ring"),TEXT("pinky"),TEXT("thumb")})
		{
			for (int32 Joint=1; Joint<=3; ++Joint)
			{
				const FName Bone(*FString::Printf(TEXT("%s_0%d_%s"),Finger,Joint,Side));
				const int32 Index=ArmsPresentation->GetBoneIndex(Bone);
				if (ArmsPresentation->BoneSpaceTransforms.IsValidIndex(Index)) { SprintFingerRotations.Add(Bone,ArmsPresentation->BoneSpaceTransforms[Index].GetRotation()); }
			}
		}
	}
	if (UAnimInstance* Anim=GetFirstPersonMesh()->GetAnimInstance())
	{
		if (CurrentWeapon->GetSprintAnimation())
		{
			ActiveSprintMontage=Anim->PlaySlotAnimationAsDynamicMontage(CurrentWeapon->GetSprintAnimation(),TEXT("Arms"),.34f,.38f,1.12f);
			if (ActiveSprintMontage && ActiveSprintMontage->CompositeSections.Num()>0)
			{
				const FName Section=ActiveSprintMontage->CompositeSections[0].SectionName;
				Anim->Montage_SetNextSection(Section,Section,ActiveSprintMontage);
			}
		}
	}
}

void AShooterCharacter::StopSprintAnimation()
{
	bSprintPresentationActive=false;
	if (ActiveSprintMontage)
	{
		if (UAnimInstance* Anim = GetFirstPersonMesh()->GetAnimInstance()) { Anim->Montage_Stop(0.38f,ActiveSprintMontage); }
		ActiveSprintMontage = nullptr;
	}
}

void AShooterCharacter::UpdateWeaponHUD(int32 CurrentAmmo, int32 MagazineSize)
{
	OnBulletCountUpdated.Broadcast(MagazineSize, CurrentAmmo);
}

FVector AShooterCharacter::GetWeaponTargetLocation()
{
	// trace ahead from the camera viewpoint
	FHitResult OutHit;

	const FVector Start = GetFirstPersonCameraComponent()->GetComponentLocation();
	const FVector Aim=HasAuthority() && !IsLocallyControlled() && Controller ? Controller->GetControlRotation().Vector() : GetFirstPersonCameraComponent()->GetForwardVector();
	const FVector End = Start + Aim * MaxAimDistance;

	FCollisionQueryParams QueryParams;
	QueryParams.AddIgnoredActor(this);
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->IgnoreOtherPhases(QueryParams,this); }

	GetWorld()->LineTraceSingleByChannel(OutHit, Start, End, ECC_Visibility, QueryParams);

	// return either the impact point or the trace end
	return OutHit.bBlockingHit ? OutHit.ImpactPoint : OutHit.TraceEnd;
}

void AShooterCharacter::AddWeaponClass(const TSubclassOf<AShooterWeapon>& WeaponClass)
{
	if (!HasAuthority()) { return; }
	if (!WeaponClass) { return; }
	// do we already own this weapon?
	AShooterWeapon* OwnedWeapon = FindWeaponOfType(WeaponClass);
	if (OwnedWeapon)
	{
		DoEquipWeaponSlot(OwnedWeapons.Find(OwnedWeapon));
		return;
	}
	if (OwnedWeapons.Num() >= 3) { return; }

	if (!OwnedWeapon)
	{
		// spawn the new weapon
		FActorSpawnParameters SpawnParams;
		SpawnParams.Owner = this;
		SpawnParams.Instigator = this;
		SpawnParams.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
		SpawnParams.TransformScaleMethod = ESpawnActorScaleMethod::MultiplyWithRoot;

		AShooterWeapon* AddedWeapon = GetWorld()->SpawnActor<AShooterWeapon>(WeaponClass, GetActorTransform(), SpawnParams);

		if (AddedWeapon)
		{
			// add the weapon to the owned list
			OwnedWeapons.Add(AddedWeapon);
			if (bWeaponLoadoutReady && CurrentWeapon)
			{
				AddedWeapon->SetActorHiddenInGame(true);
				DoEquipWeaponSlot(OwnedWeapons.Num()-1);
				return;
			}

			// if we have an existing weapon, deactivate it
			if (CurrentWeapon)
			{
				CurrentWeapon->DeactivateWeapon();
			}

			// switch to the new weapon
			CurrentWeapon = AddedWeapon;
			CurrentWeapon->ActivateWeapon(PlayerTag);
		}
	}
}

void AShooterCharacter::OnWeaponActivated(AShooterWeapon* Weapon)
{
	PendingReloadWeapon.Reset();
	StopSprintAnimation();
	// Preserve the running weight while the newly equipped gun is drawn.
	// The gait phase already belongs to locomotion and must not restart here.
	if (!bSprintSwitchCarry || !bSprintHeld) { SprintBlend=0.0f; }
	SprintFireReadyTime=-1;
	// update the bullet counter
	OnBulletCountUpdated.Broadcast(Weapon->GetMagazineSize(), Weapon->GetBulletCount());

	// set the character mesh AnimInstances
	if (IsLocallyControlled() && Controller) { GetFirstPersonMesh()->SetAnimInstanceClass(Weapon->GetFirstPersonAnimInstanceClass()); }
	// All FP weapons can share an AnimClass. SetAnimInstanceClass then keeps
	// the old instance, including a fading jog. Never cache that as the new
	// weapon's permanent held pose; the weapon is hidden at the draw start.
	if (UAnimInstance* Anim=GetFirstPersonMesh()->GetAnimInstance()) { Anim->StopAllMontages(0.0f); }
	GetMesh()->SetAnimInstanceClass(Weapon->GetThirdPersonAnimInstanceClass());
	Viewmodel->AddTickPrerequisiteComponent(Weapon->GetFirstPersonMesh());
	WeaponRestTransform = Weapon->GetFirstPersonMesh()->GetRelativeTransform();
	WeaponKick = WeaponKickVelocity = 0.0f;
	ReloadHandBlend=0.0f;
	bHeldPoseReady=false;
	bGripPoseReady=false;
	bElbowsReady=false;
	HeldFingerRotations.Reset();
	HeldPoseReadyTime=GetWorld()->GetTimeSeconds()+.06f;
}

void AShooterCharacter::OnWeaponDeactivated(AShooterWeapon* Weapon)
{
	StopSprintAnimation();
	Weapon->GetFirstPersonMesh()->SetRelativeTransform(WeaponRestTransform);
}

void AShooterCharacter::OnSemiWeaponRefire()
{
	// unused
}

AShooterWeapon* AShooterCharacter::FindWeaponOfType(TSubclassOf<AShooterWeapon> WeaponClass) const
{
	// check each owned weapon
	for (AShooterWeapon* Weapon : OwnedWeapons)
	{
		if (Weapon->IsA(WeaponClass))
		{
			return Weapon;
		}
	}

	// weapon not found
	return nullptr;

}

void AShooterCharacter::Die()
{
	if (bDeathPresented) { return; }bDeathPresented=true;
	if (HoverBike) { HoverBike->ForceDismount(); }
	ArmsPresentation->SetVisibility(false);
	GetWorldTimerManager().ClearTimer(WeaponSwitchTimer);
	bSwitchingWeapons = false;
	PendingWeaponSlot = INDEX_NONE;
	bWantsToFire = false;
	// deactivate the weapon
	if (IsValid(CurrentWeapon))
	{
		CurrentWeapon->DeactivateWeapon();
	}
	bAimHeld = false;
	bSprintHeld = false;

	// increment the team score
	if (AShooterGameMode* GM = HasAuthority() ? Cast<AShooterGameMode>(GetWorld()->GetAuthGameMode()) : nullptr)
	{
		GM->IncrementTeamScore(TeamByte);
	}

	// grant the death tag to the character
	Tags.Add(DeathTag);
		
	// stop character movement
	GetCharacterMovement()->StopMovementImmediately();
	GetCharacterMovement()->DisableMovement();

	// disable collision
	GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);

	// disable controls
	DisableInput(nullptr);

	// reset the bullet counter UI
	OnBulletCountUpdated.Broadcast(0, 0);

	// call the BP handler
	if (ThirdPersonPresentation) { ThirdPersonPresentation->ReleaseToDeathMesh(); }
	BP_OnDeath();

	// schedule character respawn
	if (HasAuthority()) { GetWorld()->GetTimerManager().SetTimer(RespawnTimer, this, &AShooterCharacter::OnRespawn, RespawnTime, false); }
}

void AShooterCharacter::OnRespawn()
{
	// destroy the character to force the PC to respawn
	Destroy();
}

bool AShooterCharacter::IsDead() const
{
	// the character is dead if their current HP drops to zero
	return CurrentHP <= 0.0f;
}

void AShooterCharacter::SetTeam(uint8 Team)
{
	TeamByte = Team;
}
