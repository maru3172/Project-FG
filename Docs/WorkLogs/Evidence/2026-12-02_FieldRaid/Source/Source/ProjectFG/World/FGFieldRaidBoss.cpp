#include "World/FGFieldRaidBoss.h"
#include "World/FGFieldRaidSite.h"
#include "ShooterCharacter.h"
#include "AIController.h"
#include "Animation/AnimSequence.h"
#include "Components/CapsuleComponent.h"
#include "Components/DecalComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "Kismet/GameplayStatics.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Net/UnrealNetwork.h"
#include "UObject/ConstructorHelpers.h"
#include "Sound/SoundBase.h"
#include "Sound/SoundAttenuation.h"

AFGFieldRaidBoss::AFGFieldRaidBoss()
{
	bReplicates=true;SetReplicateMovement(true);
	SetNetCullDistanceSquared(FMath::Square(25000.0f));
	AIControllerClass=AAIController::StaticClass();AutoPossessAI=EAutoPossessAI::Disabled;
	bIsZoneBoss=true;WeaponClass=nullptr;
	GetCharacterMovement()->MaxWalkSpeed=420;
	GetCharacterMovement()->MaxAcceleration=12000;
	GetCharacterMovement()->BrakingDecelerationWalking=6500;
	GetCharacterMovement()->bOrientRotationToMovement=false;
	bUseControllerRotationYaw=false;
	for (int32 I=0;I<3;++I)
	{
		UDecalComponent* Decal=CreateDefaultSubobject<UDecalComponent>(*FString::Printf(TEXT("Attack tell %d"),I));
		Decal->SetupAttachment(GetCapsuleComponent());Decal->SetAbsolute(true,true,true);
		Decal->SetVisibility(false);Decal->SetFadeScreenSize(.001f);WarningDecals.Add(Decal);
	}
	Tags.Add(TEXT("FieldRaidBoss"));Tags.Add(TEXT("Enemy"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube"));
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Sphere(TEXT("/Engine/BasicShapes/Sphere"));
	const FName Bones[]={TEXT("spine_03"),TEXT("upperarm_l"),TEXT("upperarm_r"),TEXT("lowerarm_l"),TEXT("lowerarm_r"),TEXT("head"),TEXT("spine_03")};
	const FVector Scales[]={FVector(.42f,.36f,.32f),FVector(.24f,.28f,.22f),FVector(.24f,.28f,.22f),FVector(.32f,.18f,.18f),FVector(.32f,.18f,.18f),FVector(.22f,.2f,.24f),FVector(.2f)};
	for (int32 I=0;I<7;++I)
	{
		UStaticMeshComponent* Part=CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("RaidArmor%d"),I));
		Part->SetupAttachment(GetMesh(),Bones[I]);Part->SetStaticMesh(I==6 ? Sphere.Object : Cube.Object);
		Part->SetRelativeScale3D(Scales[I]);Part->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Part->SetCanEverAffectNavigation(false);ArmorPieces.Add(Part);
	}
	ArmorPieces.Last()->SetRelativeLocation(FVector(-14,0,0));
}

void AFGFieldRaidBoss::BeginPlay()
{
	Super::BeginPlay();
	for (UDecalComponent* Decal:WarningDecals)
	{
		UMaterialInstanceDynamic* Material=WarningMaterial ? UMaterialInstanceDynamic::Create(WarningMaterial,this) : nullptr;
		if (Material) { Decal->SetDecalMaterial(Material); }
		WarningInstances.Add(Material);
	}
	if (!ArmorPieces.IsEmpty()) { CoreMaterial=ArmorPieces.Last()->CreateDynamicMaterialInstance(0); }
	OnRep_Combat();
}

float AFGFieldRaidBoss::Now() const { return Site ? Site->GetServerTime() : GetWorld()->GetTimeSeconds(); }

FVector AFGFieldRaidBoss::GroundAt(FVector Position) const
{
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(RaidGround),false,this);
	if (GetWorld()->LineTraceSingleByObjectType(Hit,Position+FVector(0,0,4000),Position-FVector(0,0,8000),FCollisionObjectQueryParams(ECC_WorldStatic),Params)) { return Hit.ImpactPoint; }
	return Position-FVector(0,0,GetCapsuleComponent()->GetScaledCapsuleHalfHeight());
}

void AFGFieldRaidBoss::SetStage(EFGRaidStage Stage,float Duration)
{
	Combat.Stage=Stage;Combat.StartTime=Now();StageUntil=Now()+Duration;
	if (Stage!=EFGRaidStage::Pursuit && Stage!=EFGRaidStage::Active)
	{
		if (AAIController* AI=Cast<AAIController>(GetController())) { AI->StopMovement(); }
		GetCharacterMovement()->StopMovementImmediately();
	}
	ForceNetUpdate();
}

void AFGFieldRaidBoss::BeginAttack(AShooterCharacter* Target)
{
	if (!Site || !Target) { return; }
	static const EFGRaidAttack Harvest[]={EFGRaidAttack::Slam,EFGRaidAttack::Charge,EFGRaidAttack::Wave,EFGRaidAttack::Charge};
	static const EFGRaidAttack Glacier[]={EFGRaidAttack::Bombardment,EFGRaidAttack::Wave,EFGRaidAttack::Storm,EFGRaidAttack::Bombardment};
	static const EFGRaidAttack Jungle[]={EFGRaidAttack::Slam,EFGRaidAttack::Roots,EFGRaidAttack::Charge,EFGRaidAttack::Bombardment};
	Combat.Attack=(Archetype==1 ? Glacier : Archetype==2 ? Jungle : Harvest)[AttackCount%4];
	const float TargetDistance=FVector::Dist2D(GetActorLocation(),Target->GetActorLocation());
	if (TargetDistance>(Combat.Attack==EFGRaidAttack::Storm ? 6000 : 4700)) { Combat.Attack=EFGRaidAttack::Bombardment; }
	Combat.Target=Target;Combat.Origin=GroundAt(GetActorLocation());
	if (Combat.Attack==EFGRaidAttack::Slam && FVector::Dist2D(GetActorLocation(),Target->GetActorLocation())>1800) { Combat.Attack=EFGRaidAttack::Charge; }
	Combat.Direction=(Target->GetActorLocation()-GetActorLocation()).GetSafeNormal2D();
	if (Combat.Direction.IsNearlyZero()) { Combat.Direction=GetActorForwardVector(); }
	Combat.Windup=IsEnraged() ? 1.05f : 1.3f;Combat.ActiveSeconds=.18f;
	Combat.Recovery=IsEnraged() ? 1.45f : 1.9f;Combat.Radius=1100;
	Combat.ImpactPoints.Reset();
	if (Combat.Attack==EFGRaidAttack::Charge)
	{
		Combat.Windup=IsEnraged() ? 1.15f : 1.5f;
		Combat.ActiveSeconds=Archetype==2 ? 1.25f : 1.8f;
		Combat.Radius=FMath::Clamp(FVector::Dist2D(GetActorLocation(),Target->GetActorLocation())+900,2200.0f,Archetype==2 ? 3000.0f : 4200.0f);
		Combat.ImpactPoints.Add(Combat.Origin+Combat.Direction*Combat.Radius);
	}
	else if (Combat.Attack==EFGRaidAttack::Wave || Combat.Attack==EFGRaidAttack::Roots)
	{
		Combat.Windup=1.7f;Combat.ActiveSeconds=2.2f;Combat.Radius=4800;
	}
	else if (Combat.Attack==EFGRaidAttack::Storm)
	{
		// Enough sprint time to reach a windbreak from anywhere in the storm.
		Combat.Windup=5.5f;Combat.Radius=6500;Combat.Recovery=2.8f;
	}
	else if (Combat.Attack==EFGRaidAttack::Bombardment)
	{
		Combat.Windup=IsEnraged() ? 1.3f : 1.65f;Combat.Radius=650;
		Combat.ActiveSeconds=Archetype==2 ? 1.1f : .18f;
		const auto Players=Site->GetLivingParticipants();
		for (int32 I=0;I<3;++I)
		{
			FVector Point=Target->GetActorLocation();
			if (Players.Num()>=3) { Point=Players[(AttackCount+I)%Players.Num()]->GetActorLocation(); }
			else if (I>0) { Point+=FVector(-Combat.Direction.Y,Combat.Direction.X,0)*(I==1 ? 1100 : -1100); }
			Combat.ImpactPoints.Add(GroundAt(Point));
		}
	}
	HitPlayers.Reset();LastActiveAge=0;++AttackCount;++Combat.Serial;
	SetStage(EFGRaidStage::Windup,Combat.Windup);
}

bool AFGFieldRaidBoss::HasSightTo(const AShooterCharacter* Player) const
{
	FHitResult Hit;
	FCollisionQueryParams Params(SCENE_QUERY_STAT(RaidCoverSight),false,this);
	// Static windbreaks shield everyone behind them; another player's body
	// cannot accidentally make the rest of the party immune to a storm.
	return !GetWorld()->LineTraceSingleByObjectType(Hit,GroundAt(GetActorLocation())+FVector(0,0,450),Player->GetActorLocation()+FVector(0,0,55),FCollisionObjectQueryParams(ECC_WorldStatic),Params);
}

void AFGFieldRaidBoss::ApplyAttack(float PreviousAge,float Age)
{
	if (!Site) { return; }
	for (AShooterCharacter* Player:Site->GetLivingParticipants())
	{
		if (HitPlayers.Contains(Player)) { continue; }
		const FVector P=Player->GetActorLocation();
		const float Feet=P.Z-Player->GetCapsuleComponent()->GetScaledCapsuleHalfHeight();
		const float Distance=FVector::Dist2D(P,Combat.Origin);
		bool Hit=false;float Damage=165;
		switch (Combat.Attack)
		{
		case EFGRaidAttack::Slam:
			Hit=Distance<=Combat.Radius+35 && Feet-GroundAt(P).Z<60 && HasSightTo(Player);break;
		case EFGRaidAttack::Charge:
			Hit=FVector::Dist2D(P,GetActorLocation())<GetCapsuleComponent()->GetScaledCapsuleRadius()+170 && FMath::Abs(Feet-GroundAt(GetActorLocation()).Z)<250;
			Damage=235;break;
		case EFGRaidAttack::Wave:
		case EFGRaidAttack::Roots:
		{
			const float A=Combat.Radius*FMath::Clamp(PreviousAge/Combat.ActiveSeconds,0.0f,1.0f);
			const float B=Combat.Radius*FMath::Clamp(Age/Combat.ActiveSeconds,0.0f,1.0f);
			const float Ground=Combat.Attack==EFGRaidAttack::Roots ? Combat.Origin.Z : GroundAt(P).Z;
			Hit=Distance>=A-145 && Distance<=B+145 && Feet-Ground<60;
			Damage=180;break;
		}
		case EFGRaidAttack::Storm:
			Hit=Distance<Combat.Radius && HasSightTo(Player);Damage=230;break;
		case EFGRaidAttack::Bombardment:
			for (const FVector& Point:Combat.ImpactPoints)
			{
				if (FVector::Dist2D(P,Point)<Combat.Radius+35 && FMath::Abs(Feet-Point.Z)<600) { Hit=true;break; }
			}
			Damage=185;break;
		}
		if (Hit)
		{
			HitPlayers.Add(Player);
			if (UGameplayStatics::ApplyDamage(Player,Damage,GetController(),this,nullptr)>0) { ++DamagingHits; }
		}
	}
}

void AFGFieldRaidBoss::UpdateAuthority(float DeltaSeconds)
{
	if (!Site || CurrentHP<=0)
	{
		if (Combat.Stage!=EFGRaidStage::Defeated) { SetStage(EFGRaidStage::Defeated,0); }
		return;
	}
	if (!Site->bEngaged)
	{
		if (Combat.Stage!=EFGRaidStage::Dormant) { SetStage(EFGRaidStage::Dormant,0); }
		return;
	}
	const auto Players=Site->GetLivingParticipants();
	if (Players.IsEmpty()) { if (AAIController* AI=Cast<AAIController>(GetController())) { AI->StopMovement(); } return; }
	if (Combat.Stage==EFGRaidStage::Dormant) { SetStage(EFGRaidStage::Pursuit,.65f); }
	const float Time=Now();
	if (Combat.Stage==EFGRaidStage::Pursuit)
	{
		AShooterCharacter* Target=Players[AttackCount%Players.Num()];
		SetActorRotation(FMath::RInterpTo(GetActorRotation(),(Target->GetActorLocation()-GetActorLocation()).GetSafeNormal2D().Rotation(),DeltaSeconds,4));
		FVector Destination=Target->GetActorLocation();
		const FVector FromHome=(Destination-Site->GetActorLocation()).GetClampedToMaxSize2D(Site->ArenaRadius*.65f);
		Destination=Site->GetActorLocation()+FromHome;
		if (Time>=NextMoveTime)
		{
			GetCharacterMovement()->MaxWalkSpeed=Archetype==2 ? 540 : 420;
			if (AAIController* AI=Cast<AAIController>(GetController())) { AI->MoveToLocation(Destination,850); }
			NextMoveTime=Time+.5f;
		}
		if (Time>=StageUntil && (FVector::Dist2D(GetActorLocation(),Target->GetActorLocation())<2700 || Time-StageUntil>2.0f)) { BeginAttack(Target); }
	}
	else if (Combat.Stage==EFGRaidStage::Windup && Time>=StageUntil)
	{
		SetStage(EFGRaidStage::Active,Combat.ActiveSeconds);LastActiveAge=0;
		if (Combat.Attack==EFGRaidAttack::Charge) { GetCharacterMovement()->MaxWalkSpeed=Archetype==2 ? 2100 : 1800; }
	}
	else if (Combat.Stage==EFGRaidStage::Active)
	{
		const float Age=FMath::Min(Time-Combat.StartTime,Combat.ActiveSeconds);
		if (Combat.Attack==EFGRaidAttack::Charge)
		{
			FHitResult Obstacle;FCollisionQueryParams Params(SCENE_QUERY_STAT(RaidChargeObstacle),false,this);
			if (GetWorld()->LineTraceSingleByChannel(Obstacle,GetActorLocation(),GetActorLocation()+Combat.Direction*(GetCapsuleComponent()->GetScaledCapsuleRadius()+150),ECC_Visibility,Params) && Site->BreakCover(Obstacle.GetComponent())) { DisableFromPattern(4);return; }
			const float Travel=FVector::DotProduct(GetActorLocation()-Combat.Origin,Combat.Direction);
			if (Travel<Combat.Radius) { AddMovementInput(Combat.Direction); }
		}
		ApplyAttack(LastActiveAge,Age);LastActiveAge=Age;
		if (Time>=StageUntil)
		{
			// These counters are pattern outcomes, never accumulated damage.
			if ((Combat.Attack==EFGRaidAttack::Storm || Combat.Attack==EFGRaidAttack::Roots) && HitPlayers.IsEmpty()) { DisableFromPattern(Combat.Attack==EFGRaidAttack::Storm ? 5.0f : 4.5f); }
			else { SetStage(EFGRaidStage::Recovery,Combat.Recovery); }
		}
	}
	else if ((Combat.Stage==EFGRaidStage::Recovery || Combat.Stage==EFGRaidStage::Disabled) && Time>=StageUntil) { SetStage(EFGRaidStage::Pursuit,.35f); }
}

void AFGFieldRaidBoss::DisableFromPattern(float Duration)
{
	if (!HasAuthority() || CurrentHP<=0) { return; }
	++CounteredPatterns;
	SetStage(EFGRaidStage::Disabled,Duration);
}

float AFGFieldRaidBoss::TakeDamage(float Damage,const FDamageEvent& Event,AController* EventInstigator,AActor* Causer)
{
	AShooterCharacter* Player=EventInstigator ? Cast<AShooterCharacter>(EventInstigator->GetPawn()) : nullptr;
	if (!HasAuthority() || !CanBeDamaged() || !Site || !Site->IsParticipant(Player) || Damage<=0 || CurrentHP<=0) { return 0; }
	Site->RegisterDamage(Player);
	const bool Exposed=Combat.Stage==EFGRaidStage::Disabled;
	const float Front=FVector::DotProduct(GetActorForwardVector(),(Player->GetActorLocation()-GetActorLocation()).GetSafeNormal2D());
	const float Multiplier=Exposed ? 1.6f : Front>.3f ? .65f : 1.0f;
	const float Applied=Super::TakeDamage(Damage*Multiplier,Event,EventInstigator,Causer);
	if (CurrentHP<=0) { SetStage(EFGRaidStage::Defeated,0); }
	return Applied;
}

void AFGFieldRaidBoss::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (HasAuthority()) { UpdateAuthority(DeltaSeconds); }
	if ((Combat.Stage==EFGRaidStage::Windup || Combat.Stage==EFGRaidStage::Active) && !Combat.Direction.IsNearlyZero())
	{
		SetActorRotation(FMath::RInterpTo(GetActorRotation(),Combat.Direction.Rotation(),DeltaSeconds,8));
	}
	UpdatePresentation();
}

void AFGFieldRaidBoss::OnRep_Combat() { UpdatePresentation(); }

float AFGFieldRaidBoss::GetTelegraphProgress() const
{
	return Combat.Stage==EFGRaidStage::Windup ? FMath::Clamp((Now()-Combat.StartTime)/FMath::Max(.1f,Combat.Windup),0.0f,1.0f) : 0;
}

FText AFGFieldRaidBoss::GetAttackCue() const
{
	if (Combat.Stage==EFGRaidStage::Disabled) { return FText::FromString(TEXT("패턴 공략 성공 · 무력화 · 집중 공격 기회")); }
	if (Combat.Stage==EFGRaidStage::Recovery) { return FText::FromString(TEXT("공격 후 빈틈 · 측면을 노리세요")); }
	if (Combat.Stage!=EFGRaidStage::Windup && Combat.Stage!=EFGRaidStage::Active) { return FText::GetEmpty(); }
	switch (Combat.Attack)
	{
	case EFGRaidAttack::Charge:return FText::FromString(Archetype==0 ? TEXT("돌진 · 옆으로 피하거나 잔해 기둥으로 유도") : TEXT("덮치기 · 표시된 진로에서 벗어나세요"));
	case EFGRaidAttack::Wave:return FText::FromString(Archetype==1 ? TEXT("빙하 충격파 · 고리에 맞춰 점프") : TEXT("지진 충격파 · 고리에 맞춰 점프"));
	case EFGRaidAttack::Roots:return FText::FromString(TEXT("뿌리 파동 · 점프하거나 높은 잔해로"));
	case EFGRaidAttack::Storm:return FText::FromString(TEXT("백야 폭풍 · 관측 방벽 뒤로 엄폐"));
	case EFGRaidAttack::Bombardment:return FText::FromString(Archetype==2 ? TEXT("포자 낙하 · 표시된 지면을 떠나세요") : Archetype==0 ? TEXT("잔해 투척 · 표시된 지면을 떠나세요") : TEXT("관측 포격 · 표시된 지면을 떠나세요"));
	default:return FText::FromString(TEXT("지면 강타 · 범위 밖으로 피하거나 점프"));
	}
}

void AFGFieldRaidBoss::UpdatePresentation()
{
	const bool Telling=Combat.Stage==EFGRaidStage::Windup;
	const bool Active=Combat.Stage==EFGRaidStage::Active;
	const float Age=Now()-Combat.StartTime;
	const bool Wave=Combat.Attack==EFGRaidAttack::Wave || Combat.Attack==EFGRaidAttack::Roots;
	if (CoreMaterial) { CoreMaterial->SetScalarParameterValue(TEXT("Glow"),Combat.Stage==EFGRaidStage::Disabled ? 7.0f : 1.5f); }
	for (int32 I=0;I<WarningDecals.Num();++I)
	{
		const bool Bomb=Combat.Attack==EFGRaidAttack::Bombardment;
		const bool Visible=CurrentHP>0 && (Telling || Active) && (I==0 || Bomb) && (!Bomb || Combat.ImpactPoints.IsValidIndex(I));
		UDecalComponent* Decal=WarningDecals[I];Decal->SetVisibility(Visible);
		if (!Visible || !WarningInstances.IsValidIndex(I) || !WarningInstances[I]) { continue; }
		FVector Center=Bomb ? Combat.ImpactPoints[I] : Combat.Origin;
		float HalfWidth=Combat.Radius,HalfLength=Combat.Radius;
		const bool Charge=Combat.Attack==EFGRaidAttack::Charge;
		if (Charge) { Center=Combat.Origin+Combat.Direction*(Combat.Radius*.5f);HalfWidth=380;HalfLength=Combat.Radius*.5f; }
		Decal->SetWorldLocationAndRotation(Center+FVector(0,0,700),FRotator(-90,Combat.Direction.Rotation().Yaw,0));
		Decal->DecalSize=FVector(4500,HalfWidth,HalfLength);
		UMaterialInstanceDynamic* M=WarningInstances[I];
		M->SetScalarParameterValue(TEXT("Shape"),Charge ? 1 : 0);
		M->SetScalarParameterValue(TEXT("Wave"),Wave && Active ? 1 : 0);
		M->SetScalarParameterValue(TEXT("Radius"),Wave && Active ? FMath::Clamp(Age/Combat.ActiveSeconds,0.0f,1.0f) : 1);
		M->SetScalarParameterValue(TEXT("Intensity"),Telling ? .55f+.45f*GetTelegraphProgress() : 1.2f);
		M->SetVectorParameterValue(TEXT("Tint"),Archetype==1 ? FLinearColor(.4f,.75f,1) : Archetype==2 ? FLinearColor(.7f,1,.2f) : FLinearColor(1,.25f,.06f));
	}
	if (Combat.Stage==EFGRaidStage::Defeated)
	{
		if (GetNetMode()==NM_Client && !GetMesh()->IsSimulatingPhysics()) { GetCapsuleComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);GetMesh()->SetSimulatePhysics(true); }
		return;
	}
	const bool Attacking=Telling || Active;
	if (VisualSerial!=Combat.Serial || VisualStage!=Combat.Stage)
	{
		if (GetNetMode()!=NM_DedicatedServer)
		{
			USoundBase* Sound=Telling ? TelegraphSound.Get() : Active ? ImpactSound.Get() : nullptr;
			if (Sound) { UGameplayStatics::PlaySoundAtLocation(this,Sound,Combat.Origin,.7f,1,0,SoundAttenuation); }
		}
		UAnimSequence* Animation=Attacking ? AttackAnimation.Get() : Combat.Stage==EFGRaidStage::Pursuit ? WalkAnimation.Get() : IdleAnimation.Get();
		if (Animation)
		{
			GetMesh()->PlayAnimation(Animation,!Attacking);
			GetMesh()->SetPlayRate(Attacking ? 0 : Combat.Stage==EFGRaidStage::Pursuit ? .7f : 1.0f);
		}
		VisualSerial=Combat.Serial;VisualStage=Combat.Stage;
	}
	if (Attacking && AttackAnimation)
	{
		const float Phase=Telling ? GetTelegraphProgress()*.56f : .56f+.44f*FMath::Clamp(Age/FMath::Max(.1f,Combat.ActiveSeconds),0.0f,1.0f);
		GetMesh()->SetPosition(AttackAnimation->GetPlayLength()*Phase,false);
	}
}

void AFGFieldRaidBoss::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AFGFieldRaidBoss,Site);DOREPLIFETIME(AFGFieldRaidBoss,Archetype);
	DOREPLIFETIME(AFGFieldRaidBoss,Combat);DOREPLIFETIME(AFGFieldRaidBoss,CounteredPatterns);
	DOREPLIFETIME(AFGFieldRaidBoss,AttackCount);DOREPLIFETIME(AFGFieldRaidBoss,DamagingHits);
}
