#include "World/FGRegionalActivity.h"
#include "World/FGWorldDirector.h"
#include "World/FGPatrolCamp.h"
#include "World/FGPatrolController.h"
#include "World/FGHoverBikeComponent.h"
#include "ShooterCharacter.h"
#include "ShooterNPC.h"
#include "Components/StaticMeshComponent.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "NavigationSystem.h"
#include "Kismet/GameplayStatics.h"
#include "Net/UnrealNetwork.h"
#include "UObject/ConstructorHelpers.h"
#include "World/FGWorldTravelSubsystem.h"
#include "Engine/GameInstance.h"

namespace
{
	FLinearColor ActivityColor(EFGActivityKind Kind)
	{
		return Kind==EFGActivityKind::Growth ? FLinearColor(.24f,.95f,.5f) : Kind==EFGActivityKind::Relay ? FLinearColor(.25f,.65f,1) : FLinearColor(1,.65f,.18f);
	}
	void Tint(UStaticMeshComponent* Mesh,FLinearColor Color)
	{
		if (!Mesh || Mesh->GetWorld()->GetNetMode()==NM_DedicatedServer) { return; }
		if (UMaterialInstanceDynamic* Material=Cast<UMaterialInstanceDynamic>(Mesh->GetMaterial(0))) { Material->SetVectorParameterValue(TEXT("Color"),Color); }
		else if (UMaterialInterface* Base=LoadObject<UMaterialInterface>(nullptr,TEXT("/Game/World/Prototype/Materials/M_Activity.M_Activity")))
		{
			UMaterialInstanceDynamic* Dynamic=UMaterialInstanceDynamic::Create(Base,Mesh);Mesh->SetMaterial(0,Dynamic);Dynamic->SetVectorParameterValue(TEXT("Color"),Color);
		}
	}
}

AFGRegionalActivity::AFGRegionalActivity()
{
	PrimaryActorTick.bCanEverTick=true;PrimaryActorTick.TickInterval=.2f;
	bReplicates=true;bAlwaysRelevant=true;SetNetUpdateFrequency(5);
	Beacon=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Activity terminal"));SetRootComponent(Beacon);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube"));
	Beacon->SetStaticMesh(Cube.Object);Beacon->SetWorldScale3D(FVector(.8f,.8f,1.2f));
	Beacon->SetCollisionEnabled(ECollisionEnabled::NoCollision);Beacon->SetCanEverAffectNavigation(false);
	static ConstructorHelpers::FClassFinder<AShooterNPC> Enemy(TEXT("/Game/World/Prototype/Enemies/BP_RegionalPatrol"));NPCClass=Enemy.Class;
}

float AFGRegionalActivity::GetServerTime() const
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());return D ? D->GetWorldTime() : GetWorld()->GetTimeSeconds();
}
bool AFGRegionalActivity::IsRunning() const { return State==EFGActivityState::Combat || State==EFGActivityState::Objectives || State==EFGActivityState::Counterattack; }
bool AFGRegionalActivity::IsAvailable() const
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());return D && (bPublic ? D->IsEventActive(ZoneIndex) : D->IsRegionalActivityActive(ZoneIndex));
}
bool AFGRegionalActivity::IsParticipant(const AShooterCharacter* Player) const
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	return IsValid(Player) && !Player->IsDead() && D && D->CanInteract(this,Player) && FVector::DistSquared2D(Player->GetActorLocation(),GetActorLocation())<FMath::Square(4200.0f);
}
bool AFGRegionalActivity::CanUse(const AShooterCharacter* Player,const AActor* Target) const
{
	if (!Target || !IsParticipant(Player) || !IsAvailable() || (Player->GetHoverBike() && Player->GetHoverBike()->IsMounted())) { return false; }
	if (FVector::DistSquared(Player->GetActorLocation(),Target->GetActorLocation())>FMath::Square(300.0f)) { return false; }
	FVector Eye;FRotator View;Player->GetActorEyesViewPoint(Eye,View);
	if (FVector::DotProduct(View.Vector(),(Target->GetActorLocation()-Eye).GetSafeNormal())<.45f) { return false; }
	FCollisionQueryParams Params(SCENE_QUERY_STAT(ActivityUse),false,Player);Params.AddIgnoredActor(this);
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->IgnoreOtherPhases(Params,Player); }
	FHitResult Hit;GetWorld()->LineTraceSingleByChannel(Hit,Eye,Target->GetActorLocation(),ECC_Visibility,Params);
	return !Hit.bBlockingHit || Hit.GetActor()==Target;
}

AFGRegionalActivity* AFGRegionalActivity::FindFocus(AShooterCharacter* Player,AFGActivityObjective*& OutObjective)
{
	OutObjective=nullptr;if (!Player) { return nullptr; }
	for (TActorIterator<AFGRegionalActivity> It(Player->GetWorld());It;++It)
	{
		AFGRegionalActivity* Site=*It;if (!Site->IsAvailable()) { continue; }
		if (!Site->bPublic && Site->State==EFGActivityState::Ready && Site->GetServerTime()>=Site->NextAvailableTime && Site->CanUse(Player,Site)) { return Site; }
		if (Site->State!=EFGActivityState::Objectives || Site->Kind==EFGActivityKind::Growth || Site->Kind==EFGActivityKind::Signal) { continue; }
		for (AFGActivityObjective* Target:Site->Objectives)
		{
			if (IsValid(Target) && !Target->bResolved && Site->CanUse(Player,Target)) { OutObjective=Target;return Site; }
		}
	}
	return nullptr;
}

bool AFGRegionalActivity::Interact(AShooterCharacter* Player,AFGActivityObjective* Objective)
{
	if (!HasAuthority() || !CanUse(Player,Objective ? static_cast<AActor*>(Objective) : this)) { return false; }
	if (!Objective) { return !bPublic && State==EFGActivityState::Ready && GetServerTime()>=NextAvailableTime && Start(); }
	if (State!=EFGActivityState::Objectives || !Objectives.Contains(Objective) || Objective->bResolved) { return false; }
	if (Kind==EFGActivityKind::Recovery) { ObjectiveDestroyed(Objective);return true; }
	if (Kind==EFGActivityKind::Relay && !ChannelTarget)
	{
		if (LivingEnemies==0 && !SpawnWave(false)) { Finish(false,TEXT("전투 구역 준비 실패"));return false; }
		ChannelTarget=Objective;Progress=0;ForceNetUpdate();return true;
	}
	return false;
}

void AFGRegionalActivity::BeginPlay() { Super::BeginPlay(); }
void AFGRegionalActivity::EndPlay(EEndPlayReason::Type Reason)
{
	if (HasAuthority()) { ClearEncounter(); }
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->UnregisterPhaseActor(this); }
	Super::EndPlay(Reason);
}
bool AFGRegionalActivity::FindGround(const FVector& Desired,FVector& Out,bool bRequireStandingPad) const
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	const UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld());FNavLocation Ground;
	if (!D || !Nav || !Nav->ProjectPointToNavigation(Desired,Ground,FVector(500,500,3000)) || D->FindZoneAtLocation(Ground.Location)!=ZoneIndex) { return false; }
	FCollisionQueryParams Params(SCENE_QUERY_STAT(ActivityFloor),false,this);FHitResult Floor;
	if (!GetWorld()->LineTraceSingleByObjectType(Floor,Ground.Location+FVector(0,0,200),Ground.Location-FVector(0,0,350),FCollisionObjectQueryParams(ECC_WorldStatic),Params) || Floor.ImpactNormal.Z<.82f) { return false; }
	Ground.Location=Floor.ImpactPoint;
	D->IgnoreOtherPhases(Params,this);
	const FCollisionShape Standing=FCollisionShape::MakeCapsule(40,96);
	if (GetWorld()->OverlapBlockingTestByChannel(Ground.Location+FVector(0,0,100),FQuat::Identity,ECC_Pawn,Standing,Params)) { return false; }
	if (bRequireStandingPad)
	{
		const FVector Offsets[]={FVector(300,0,0),FVector(-300,0,0),FVector(0,300,0),FVector(0,-300,0)};
		for (const FVector& Offset:Offsets)
		{
			const FVector Point=Ground.Location+Offset;FHitResult Edge;
			if (!GetWorld()->LineTraceSingleByObjectType(Edge,Point+FVector(0,0,250),Point-FVector(0,0,250),FCollisionObjectQueryParams(ECC_WorldStatic),Params) || Edge.ImpactNormal.Z<.82f || FMath::Abs(Edge.ImpactPoint.Z-Ground.Location.Z)>85) { return false; }
			if (GetWorld()->OverlapBlockingTestByChannel(Edge.ImpactPoint+FVector(0,0,100),FQuat::Identity,ECC_Pawn,Standing,Params)) { return false; }
		}
	}
	for (const auto& Zone:D->Zones) { if (!Zone.bDedicatedRaidZone && Zone.RegionIndex==D->ActiveRegionIndex && FVector::DistSquared2D(Ground.Location,Zone.SpawnLocation)<FMath::Square(5500.0f)) { return false; } }
	for (const auto& Road:D->Roads) { for (int32 I=1;I<Road.Points.Num();++I) { if (FVector2D::Distance(FVector2D(Ground.Location),FVector2D(FMath::ClosestPointOnSegment(Ground.Location,Road.Points[I-1],Road.Points[I])))<1800) { return false; } } }
	const ANavigationData* Data=Nav->GetDefaultNavDataInstance();
	return Data && Nav->TestPathSync(FPathFindingQuery(nullptr,*Data,GetActorLocation(),Ground.Location)) ? (Out=Ground.Location,true) : false;
}
bool AFGRegionalActivity::SpawnWave(bool bFinal)
{
	SpawnedInWave=0;
	if (!NPCClass) { return false; }
	const int32 Count=Kind==EFGActivityKind::Hunt ? 3 : bPublic ? 4 : 3;
	for (int32 I=0;I<Count;++I)
	{
		FVector Ground;bool Found=false;
		for (int32 Attempt=0;Attempt<32 && !Found;++Attempt)
		{
			const float Angle=(I*2*PI/Count)+Attempt*.618f+(bFinal ? 1.3f : 0.0f);
			Found=FindGround(GetActorLocation()+FVector(FMath::Cos(Angle),FMath::Sin(Angle),0)*(1600+(Attempt%12)*80),Ground);
			if (Found)
			{
				for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It) { if (APawn* Player=(*It)->GetPawn();Player && FVector::DistSquared2D(Player->GetActorLocation(),Ground)<FMath::Square(700.0f)) { Found=false;break; } }
			}
		}
		if (!Found) { continue; }
		const FTransform Transform((GetActorLocation()-Ground).Rotation(),Ground+FVector(0,0,100));
		AShooterNPC* NPC=GetWorld()->SpawnActorDeferred<AShooterNPC>(NPCClass,Transform,this,nullptr,ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButDontSpawnIfColliding);
		if (!NPC) { continue; }
		NPC->AIControllerClass=AFGPatrolController::StaticClass();NPC->AutoPossessAI=EAutoPossessAI::Disabled;
		NPC->WorldZoneIndex=ZoneIndex;NPC->WorldPhaseIndex=PhaseIndex;NPC->Tags.AddUnique(TEXT("Enemy"));NPC->Tags.AddUnique(TEXT("ActivityEnemy"));
		if (Kind==EFGActivityKind::Hunt && I==0) { NPC->bIsZoneBoss=true;NPC->CurrentHP=650;NPC->BossName=FText::FromString(TEXT("우선 표적")); }
		UGameplayStatics::FinishSpawningActor(NPC,Transform);NPC->SpawnDefaultController();Enemies.Add(NPC);++SpawnedInWave;
	}
	LivingEnemies=SpawnedInWave;return SpawnedInWave==Count;
}
bool AFGRegionalActivity::SpawnObjectives()
{
	if (Kind==EFGActivityKind::Signal) { return true; }
	for (int32 I=0;I<3;++I)
	{
		FVector Ground;bool Found=false;
		for (int32 Attempt=0;Attempt<48 && !Found;++Attempt)
		{
			const float Angle=I*2*PI/3+.6f+Attempt*.618f;
			Found=FindGround(GetActorLocation()+FVector(FMath::Cos(Angle),FMath::Sin(Angle),0)*(750+(Attempt%16)*65),Ground,true);
			if (Found) { for (AFGActivityObjective* Other:Objectives) { if (FVector::DistSquared2D(Other->GetActorLocation(),Ground)<FMath::Square(450.0f)) { Found=false;break; } } }
		}
		if (!Found) { return false; }
		const float Height=Kind==EFGActivityKind::Relay ? 90 : Kind==EFGActivityKind::Recovery ? 35 : 65;
		const FTransform Transform(FRotator(0,I*65,0),Ground+FVector(0,0,Height));
		AFGActivityObjective* Target=GetWorld()->SpawnActorDeferred<AFGActivityObjective>(AFGActivityObjective::StaticClass(),Transform,this,nullptr,ESpawnActorCollisionHandlingMethod::AlwaysSpawn);
		if (!Target) { return false; }
		Target->Index=I;
		if (Kind==EFGActivityKind::Growth) { Target->Shape->SetStaticMesh(LoadObject<UStaticMesh>(nullptr,TEXT("/Engine/BasicShapes/Sphere.Sphere"))); }
		UGameplayStatics::FinishSpawningActor(Target,Transform);Objectives.Add(Target);
	}
	return true;
}
bool AFGRegionalActivity::Start()
{
	ClearEncounter();CompletedObjectives=0;Progress=0;FailureReason.Reset();AbsentSince=-1;
	if (!bPublic) { Deadline=FMath::Min(Deadline,GetServerTime()+ActivitySeconds); }
	State=EFGActivityState::Combat;
	if (!SpawnWave(false)) { Finish(false,TEXT("전투 구역 준비 실패"));return false; }
	ForceNetUpdate();return true;
}
void AFGRegionalActivity::ClearEncounter()
{
	ChannelTarget=nullptr;
	for (AShooterNPC* NPC:Enemies) { if (IsValid(NPC)) { NPC->StopShooting();if (AController* AI=NPC->GetController()) { AI->UnPossess();AI->Destroy(); }NPC->Destroy(); } }
	Enemies.Reset();
	for (AFGActivityObjective* Target:Objectives) { if (IsValid(Target)) { Target->Destroy(); } }
	Objectives.Reset();LivingEnemies=0;
}
void AFGRegionalActivity::Finish(bool bSuccess,const FString& Reason)
{
	State=bSuccess ? EFGActivityState::Completed : EFGActivityState::Failed;FailureReason=Reason;
	if (bSuccess && GetGameInstance())
	{
		const uint64 Key=(uint64(uint32(ZoneIndex))<<32)|(uint64(uint32(PhaseIndex))<<1)|uint64(bPublic);
		GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>()->CompletedActivitySequences.Add(Key,Sequence);
	}
	NextAvailableTime=bSuccess ? 0 : GetServerTime()+FailureCooldown;ClearEncounter();ForceNetUpdate();
}
void AFGRegionalActivity::ObjectiveDestroyed(AFGActivityObjective* Objective)
{
	if (!HasAuthority() || State!=EFGActivityState::Objectives || !IsValid(Objective) || Objective->bResolved || !Objectives.Contains(Objective)) { return; }
	Objective->bResolved=true;Objective->ForceNetUpdate();++CompletedObjectives;ChannelTarget=nullptr;Progress=0;
	if (CompletedObjectives==3)
	{
		State=EFGActivityState::Counterattack;if (!SpawnWave(true)) { Finish(false,TEXT("전투 구역 준비 실패")); }
	}
	ForceNetUpdate();
}
void AFGRegionalActivity::Tick(float Dt)
{
	Super::Tick(Dt);AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());if (!D) { return; }
	if (!bRegistered) { D->RegisterPhaseActor(this);bRegistered=true; }
	if (GetNetMode()!=NM_DedicatedServer && Beacon) { Beacon->SetVisibility(IsAvailable());Tint(Beacon,State==EFGActivityState::Completed ? FLinearColor(.3f,.8f,.6f) : ActivityColor(Kind)); }
	if (!HasAuthority()) { return; }const float Now=GetServerTime();
	const auto& Schedule=bPublic ? D->PublicEvents : D->RegionalActivities;
	const FFGPublicEvent* Event=Schedule.FindByPredicate([this](const auto& E){return E.ZoneIndex==ZoneIndex;});
	if (!IsAvailable()) { if (IsRunning()) { Finish(false,TEXT("시간 종료")); }return; }
	if (Event && Sequence!=Event->Sequence)
	{
		ClearEncounter();Sequence=Event->Sequence;State=EFGActivityState::Ready;NextAvailableTime=0;FailureReason.Reset();CompletedObjectives=0;
		Kind=bPublic ? Event->ActivityKind : static_cast<EFGActivityKind>(D->Zones[ZoneIndex].RegionIndex);Deadline=Event->EndTime;Progress=0;
		if (GetGameInstance())
		{
			const uint64 Key=(uint64(uint32(ZoneIndex))<<32)|(uint64(uint32(PhaseIndex))<<1)|uint64(bPublic);
			const int32* Completed=GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>()->CompletedActivitySequences.Find(Key);
			if (Completed && *Completed==Sequence) { State=EFGActivityState::Completed; }
		}
	}
	if (!bPublic && State==EFGActivityState::Failed && Now>=NextAvailableTime) { State=EFGActivityState::Ready;Progress=0;if (Event) { Deadline=Event->EndTime; } }
	TArray<AShooterCharacter*> Players;
	for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It) { if (AShooterCharacter* Player=Cast<AShooterCharacter>((*It)->GetPawn());IsParticipant(Player)) { Players.Add(Player); } }
	if (bPublic && State==EFGActivityState::Ready && Players.ContainsByPredicate([this](const auto* P){return FVector::DistSquared2D(P->GetActorLocation(),GetActorLocation())<FMath::Square(2800.0f);})) { Start(); }
	if (!IsRunning()) { return; }
	if (Now>=Deadline) { Finish(false,TEXT("시간 종료"));return; }
	LivingEnemies=0;bool Missing=false;
	for (AShooterNPC* NPC:Enemies) { if (!IsValid(NPC)) { Missing=true; }else if (NPC->CurrentHP>0) { ++LivingEnemies; } }
	// Removed actors are not evidence of combat kills.
	if (Missing) { Finish(false,TEXT("전투 대상 소실"));return; }
	Enemies.RemoveAll([](AShooterNPC* NPC){if (NPC->CurrentHP<=0) { NPC->SetLifeSpan(6);return true; }return false;});
	// Observe genuine deaths even during a brief absence, before their bodies
	// expire. Objective/capture progression still requires a living participant.
	if (Players.IsEmpty()) { if (AbsentSince<0) { AbsentSince=Now; }if (Now-AbsentSince>=AbandonSeconds) { Finish(false,TEXT("참여자 이탈")); }return; }AbsentSince=-1;
	if ((State==EFGActivityState::Combat || State==EFGActivityState::Counterattack) && LivingEnemies==0)
	{
		if (State==EFGActivityState::Counterattack || Kind==EFGActivityKind::Hunt) { Finish(true);return; }
		if (Kind==EFGActivityKind::Sweep)
		{
			State=EFGActivityState::Counterattack;if (!SpawnWave(true)) { Finish(false,TEXT("전투 구역 준비 실패")); }ForceNetUpdate();return;
		}
		// Keep dead bodies briefly; do not count them in the next wave.
		Enemies.Reset();
		State=EFGActivityState::Objectives;
		if (!SpawnObjectives()) { Finish(false,TEXT("목표 구역 준비 실패"));return; }
		if (Kind==EFGActivityKind::Signal && !SpawnWave(false)) { Finish(false,TEXT("전투 구역 준비 실패"));return; }ForceNetUpdate();
	}
	if (State==EFGActivityState::Objectives && Kind==EFGActivityKind::Signal)
	{
		int32 Count=0;for (const AShooterCharacter* P:Players) { if (FVector::DistSquared2D(P->GetActorLocation(),GetActorLocation())<FMath::Square(1200.0f)) { ++Count; } }
		Progress=FMath::Min(1.0f,Progress+Dt*FMath::Min(Count,3)/FMath::Max(SignalSeconds,1.0f));
		if (Progress>=1) { State=EFGActivityState::Counterattack;if (!SpawnWave(true)) { Finish(false,TEXT("전투 구역 준비 실패")); } }
	}
	if (State==EFGActivityState::Objectives && Kind==EFGActivityKind::Relay && IsValid(ChannelTarget))
	{
		const bool Nearby=Players.ContainsByPredicate([this](const auto* P){return FVector::DistSquared(P->GetActorLocation(),ChannelTarget->GetActorLocation())<FMath::Square(300.0f);});
		if (!Nearby) { ChannelTarget=nullptr;Progress=0; }
		else { Progress=FMath::Min(1.0f,Progress+Dt/FMath::Max(ChannelSeconds,.1f));if (Progress>=1) { ObjectiveDestroyed(ChannelTarget); } }
	}
}

FString AFGRegionalActivity::GetTitle() const
{
	return GetKindTitle(Kind);
}
FString AFGRegionalActivity::GetKindTitle(EFGActivityKind ActivityKind)
{
	switch (ActivityKind) { case EFGActivityKind::Recovery:return TEXT("회수 작전");case EFGActivityKind::Relay:return TEXT("전력 복구");case EFGActivityKind::Growth:return TEXT("증식체 제거");case EFGActivityKind::Signal:return TEXT("신호 확보");case EFGActivityKind::Hunt:return TEXT("우선 표적 토벌");case EFGActivityKind::Sweep:return TEXT("침입 저지"); }return FString();
}
FString AFGRegionalActivity::GetObjectiveText() const
{
	switch (State)
	{
	case EFGActivityState::Ready:return bPublic ? TEXT("가까이 가서 참여") : TEXT("E · 활동 시작");
	case EFGActivityState::Combat:return FString::Printf(TEXT("주변 적 제압 · %d명 남음"),LivingEnemies);
	case EFGActivityState::Counterattack:return FString::Printf(TEXT("반격 저지 · %d명 남음"),LivingEnemies);
	case EFGActivityState::Completed:return TEXT("활동 완료");
	case EFGActivityState::Failed:return TEXT("활동 종료 · ")+FailureReason;
	case EFGActivityState::Objectives:
		if (Kind==EFGActivityKind::Signal) { return FString::Printf(TEXT("신호 확보 · %d%%"),FMath::RoundToInt(Progress*100)); }
		return FString::Printf(TEXT("%s · %d/3%s"),Kind==EFGActivityKind::Growth ? TEXT("증식핵 파괴") : Kind==EFGActivityKind::Relay ? TEXT("E · 중계기 복구") : TEXT("E · 물자 회수"),CompletedObjectives,Kind==EFGActivityKind::Relay && Progress>0 ? *FString::Printf(TEXT(" · %d%%"),FMath::RoundToInt(Progress*100)) : TEXT(""));
	}return FString();
}
void AFGRegionalActivity::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AFGRegionalActivity,ZoneIndex);DOREPLIFETIME(AFGRegionalActivity,PhaseIndex);DOREPLIFETIME(AFGRegionalActivity,bPublic);DOREPLIFETIME(AFGRegionalActivity,Kind);DOREPLIFETIME(AFGRegionalActivity,State);DOREPLIFETIME(AFGRegionalActivity,Sequence);DOREPLIFETIME(AFGRegionalActivity,CompletedObjectives);DOREPLIFETIME(AFGRegionalActivity,LivingEnemies);DOREPLIFETIME(AFGRegionalActivity,Progress);DOREPLIFETIME(AFGRegionalActivity,Deadline);DOREPLIFETIME(AFGRegionalActivity,NextAvailableTime);DOREPLIFETIME(AFGRegionalActivity,FailureReason);DOREPLIFETIME(AFGRegionalActivity,Objectives);
}

AFGActivityObjective::AFGActivityObjective()
{
	PrimaryActorTick.bCanEverTick=true;PrimaryActorTick.TickInterval=.2f;bReplicates=true;
	Shape=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Objective"));SetRootComponent(Shape);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube"));Shape->SetStaticMesh(Cube.Object);
	Shape->SetCollisionProfileName(TEXT("BlockAllDynamic"));Shape->SetCollisionResponseToChannel(ECC_Pawn,ECR_Ignore);Shape->SetCanEverAffectNavigation(false);
}
void AFGActivityObjective::BeginPlay() { Super::BeginPlay(); }
void AFGActivityObjective::EndPlay(EEndPlayReason::Type Reason) { if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->UnregisterPhaseActor(this); }Super::EndPlay(Reason); }
bool AFGActivityObjective::IsNetRelevantFor(const AActor* Viewer,const AActor* Target,const FVector& Location) const
{
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->IsVisibleTo(this,Viewer)) { return false; }return Super::IsNetRelevantFor(Viewer,Target,Location);
}
float AFGActivityObjective::TakeDamage(float Damage,const FDamageEvent& Event,AController* Source,AActor* Causer)
{
	AFGRegionalActivity* Site=Cast<AFGRegionalActivity>(GetOwner());const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (!HasAuthority() || !Site || !D || bResolved || Site->State!=EFGActivityState::Objectives || Site->Kind!=EFGActivityKind::Growth || !FMath::IsFinite(Damage) || Damage<=0 || !Source || !Site->IsParticipant(Cast<AShooterCharacter>(Source->GetPawn())) || !D->CanInteract(Causer ? Causer : Source,this)) { return 0; }
	const float Applied=FMath::Min(Health,Damage);Health-=Applied;if (Health<=0) { Site->ObjectiveDestroyed(this); }ForceNetUpdate();return Applied;
}
void AFGActivityObjective::Tick(float Dt)
{
	Super::Tick(Dt);const AFGRegionalActivity* Site=Cast<AFGRegionalActivity>(GetOwner());if (!Site) { return; }
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !bRegistered) { D->RegisterPhaseActor(this);bRegistered=true; }
	if (Shape)
	{
		Shape->SetCollisionEnabled(bResolved ? ECollisionEnabled::NoCollision : ECollisionEnabled::QueryAndPhysics);
		Shape->SetWorldScale3D(Site->Kind==EFGActivityKind::Relay ? FVector(.6f,.6f,1.8f) : Site->Kind==EFGActivityKind::Growth ? FVector(1.2f) : FVector(1.3f,1,.7f));
		if (GetNetMode()!=NM_DedicatedServer) { Tint(Shape,bResolved ? FLinearColor(.15f,.22f,.2f) : ActivityColor(Site->Kind)); }
	}
}
void AFGActivityObjective::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);DOREPLIFETIME(AFGActivityObjective,bResolved);DOREPLIFETIME(AFGActivityObjective,Health);DOREPLIFETIME(AFGActivityObjective,Index);
}
