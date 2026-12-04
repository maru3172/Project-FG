#include "World/FGHoverBikeComponent.h"
#include "World/FGHoverBike.h"
#include "World/FGWorldDirector.h"
#include "ShooterCharacter.h"
#include "ShooterWeapon.h"
#include "Components/CapsuleComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "GameFramework/PlayerController.h"
#include "Engine/World.h"
#include "Net/UnrealNetwork.h"

UFGHoverBikeComponent::UFGHoverBikeComponent()
{
	PrimaryComponentTick.bCanEverTick=true;PrimaryComponentTick.TickGroup=TG_PrePhysics;SetIsReplicatedByDefault(true);
}
void UFGHoverBikeComponent::BeginPlay()
{
	Super::BeginPlay();Rider=Cast<AShooterCharacter>(GetOwner());
	if (Rider) { Rider->GetCharacterMovement()->AddTickPrerequisiteComponent(this); }
}
bool UFGHoverBikeComponent::CanMount(FVector& Position) const
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (!Rider || Rider->IsDead() || !D || !D->Regions.IsValidIndex(D->ActiveRegionIndex) || !Rider->GetCharacterMovement()->IsMovingOnGround() || Rider->IsSwitchingWeapons() || (Rider->GetCurrentWeapon() && Rider->GetCurrentWeapon()->IsReloading())) { return false; }
	Position=Rider->GetActorLocation()+FVector(0,0,120-Rider->GetCapsuleComponent()->GetUnscaledCapsuleHalfHeight()+22);
	FCollisionQueryParams Params(SCENE_QUERY_STAT(HoverMountClearance),false,Rider);
	return !GetWorld()->OverlapBlockingTestByProfile(Position,FQuat::Identity,Rider->GetCapsuleComponent()->GetCollisionProfileName(),FCollisionShape::MakeCapsule(85,120),Params);
}
void UFGHoverBikeComponent::ToggleMount()
{
	if (!Rider) { return; }
	if (!Rider->HasAuthority()) { ServerToggleMount();return; }
	if (bMounted) { ForceDismount();return; }
	FVector Position;
	if (!CanMount(Position)) { FailureText=FText::FromString(TEXT("넓은 지면에서 소환 · 장전/교체 완료 후 V"));FailureUntil=GetWorld()->GetTimeSeconds()+3;return; }
	FailureUntil=-1;FailureText=FText::GetEmpty();
	Rider->HandleHoverBikePresentation(true);bMounted=true;bBoostHeld=false;
	ApplyMounted();Rider->SetActorLocation(Position,false,nullptr,ETeleportType::TeleportPhysics);Rider->ForceNetUpdate();
}
void UFGHoverBikeComponent::ServerToggleMount_Implementation() { ToggleMount(); }
void UFGHoverBikeComponent::SetBoostHeld(bool Held)
{
	if (!bMounted) { return; }bBoostHeld=Held;
	if (Rider && !Rider->HasAuthority()) { ServerSetBoost(Held); }
}
void UFGHoverBikeComponent::ServerSetBoost_Implementation(bool Held) { bBoostHeld=bMounted && Held; }
void UFGHoverBikeComponent::ApplyMounted()
{
	if (bApplied || !Rider) { return; }bApplied=true;
	auto* M=Rider->GetCharacterMovement();auto* Capsule=Rider->GetCapsuleComponent();
	OriginalRadius=Capsule->GetUnscaledCapsuleRadius();OriginalHalfHeight=Capsule->GetUnscaledCapsuleHalfHeight();OriginalSpeed=M->MaxWalkSpeed;OriginalAcceleration=M->MaxAcceleration;OriginalFriction=M->GroundFriction;OriginalBraking=M->BrakingDecelerationWalking;OriginalBrakingFriction=M->BrakingFriction;OriginalBrakingFactor=M->BrakingFrictionFactor;OriginalRotationRate=M->RotationRate;
	bWasControllerYaw=Rider->bUseControllerRotationYaw;bWasOrientToMovement=M->bOrientRotationToMovement;bWasSeparateBraking=M->bUseSeparateBrakingFriction;
	OriginalCameraResponse=Capsule->GetCollisionResponseToChannel(ECC_Camera);Capsule->SetCollisionResponseToChannel(ECC_Camera,ECR_Ignore);
	OriginalMeshCameraResponse=Rider->GetMesh()->GetCollisionResponseToChannel(ECC_Camera);Rider->GetMesh()->SetCollisionResponseToChannel(ECC_Camera,ECR_Ignore);
	Capsule->SetCapsuleSize(85,120);Rider->bUseControllerRotationYaw=false;M->bOrientRotationToMovement=true;M->RotationRate={0,160,0};
	M->GroundFriction=2.3f;M->bUseSeparateBrakingFriction=true;M->BrakingFriction=2.5f;M->BrakingFrictionFactor=1;M->BrakingDecelerationWalking=2200;
	Rider->HandleHoverBikePresentation(true);
	if (!IsValid(Bike)) { FActorSpawnParameters Params;Params.Owner=Rider;Params.SpawnCollisionHandlingOverride=ESpawnActorCollisionHandlingMethod::AlwaysSpawn;Bike=GetWorld()->SpawnActor<AFGHoverBike>(Rider->GetActorLocation(),Rider->GetActorRotation(),Params); }
	if (Bike) { Bike->SetLifeSpan(0);Bike->InitializeRider(Rider); }
	if (APlayerController* PC=Cast<APlayerController>(Rider->GetController());PC && PC->IsLocalController() && Bike) { PC->SetViewTargetWithBlend(Bike,.35f); }
}
void UFGHoverBikeComponent::ApplyDismounted()
{
	if (!bApplied || !Rider) { return; }bApplied=false;
	auto* M=Rider->GetCharacterMovement();Rider->GetCapsuleComponent()->SetCapsuleSize(OriginalRadius,OriginalHalfHeight);
	Rider->GetCapsuleComponent()->SetCollisionResponseToChannel(ECC_Camera,OriginalCameraResponse);
	Rider->GetMesh()->SetCollisionResponseToChannel(ECC_Camera,OriginalMeshCameraResponse);
	M->MaxWalkSpeed=OriginalSpeed;M->MaxAcceleration=OriginalAcceleration;M->GroundFriction=OriginalFriction;M->BrakingDecelerationWalking=OriginalBraking;M->BrakingFriction=OriginalBrakingFriction;M->BrakingFrictionFactor=OriginalBrakingFactor;M->RotationRate=OriginalRotationRate;M->bOrientRotationToMovement=bWasOrientToMovement;M->bUseSeparateBrakingFriction=bWasSeparateBraking;Rider->bUseControllerRotationYaw=bWasControllerYaw;
	const FVector Horizontal(M->Velocity.X,M->Velocity.Y,0);const FVector Bounded=Horizontal.GetClampedToMaxSize(OriginalSpeed);M->Velocity={Bounded.X,Bounded.Y,M->Velocity.Z};
	Rider->HandleHoverBikePresentation(false);
	if (APlayerController* PC=Cast<APlayerController>(Rider->GetController());PC && PC->IsLocalController()) { PC->SetViewTargetWithBlend(Rider,.3f); }
	if (IsValid(Bike)) { Bike->BeginDismount();Bike->SetLifeSpan(.4f); }
}
void UFGHoverBikeComponent::ForceDismount()
{
	if (Rider && !Rider->HasAuthority()) { if (Rider->IsLocallyControlled()) { ServerDismount(); } return; }
	if (!bMounted) { return; }bMounted=false;bBoostHeld=false;
	const float Delta=120-OriginalHalfHeight;ApplyDismounted();
	if (Rider && Rider->HasAuthority()) { Rider->AddActorWorldOffset({0,0,-Delta},true);Rider->ForceNetUpdate(); }
}
void UFGHoverBikeComponent::ServerDismount_Implementation() { ForceDismount(); }
void UFGHoverBikeComponent::OnRep_Mounted() { if (bMounted) { ApplyMounted(); } else { ApplyDismounted(); } }
void UFGHoverBikeComponent::TickComponent(float Dt,ELevelTick Type,FActorComponentTickFunction* Function)
{
	Super::TickComponent(Dt,Type,Function);if (!bMounted || !Rider) { return; }
	if (Rider->IsDead()) { ForceDismount();return; }
	Rider->GetCharacterMovement()->MaxWalkSpeed=bBoostHeld ? 3000 : 1800;
	Rider->GetCharacterMovement()->MaxAcceleration=bBoostHeld ? 2000 : 1300;
}
FText UFGHoverBikeComponent::GetStatusText() const
{
	return GetWorld() && GetWorld()->GetTimeSeconds()<FailureUntil ? FailureText : FText::FromString(bMounted ? TEXT("V 하차 · Shift 부스트") : TEXT("V 호버바이크 소환"));
}
void UFGHoverBikeComponent::EndPlay(const EEndPlayReason::Type Reason)
{
	if (IsValid(Bike)) { Bike->Destroy(); }Bike=nullptr;Super::EndPlay(Reason);
}
void UFGHoverBikeComponent::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);DOREPLIFETIME(UFGHoverBikeComponent,bMounted);DOREPLIFETIME(UFGHoverBikeComponent,bBoostHeld);
}
