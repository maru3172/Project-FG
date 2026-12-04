#include "World/FGFieldRaidSite.h"
#include "World/FGWorldDirector.h"
#include "World/FGFieldRaidBoss.h"
#include "ShooterCharacter.h"
#include "Components/BoxComponent.h"
#include "Components/BrushComponent.h"
#include "Components/CapsuleComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Controller.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/PlayerController.h"
#include "Kismet/GameplayStatics.h"
#include "NavigationSystem.h"
#include "Net/UnrealNetwork.h"
#include "UObject/ConstructorHelpers.h"

AFGFieldRaidSite::AFGFieldRaidSite()
{
	PrimaryActorTick.bCanEverTick=true;
	PrimaryActorTick.TickInterval=.2f;
	bReplicates=true;
	bAlwaysRelevant=true;
	bNetLoadOnClient=true;
	GetBrushComponent()->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	NavigationBounds=CreateDefaultSubobject<UBoxComponent>(TEXT("Raid and approach navigation"));
	NavigationBounds->SetupAttachment(GetBrushComponent());
	NavigationBounds->SetBoxExtent(FVector(10000,10000,8000));
	NavigationBounds->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	NavigationBounds->SetCanEverAffectNavigation(false);
	NavigationBounds->SetHiddenInGame(true);
	NavigationBounds->SetMobility(EComponentMobility::Static);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Cube(TEXT("/Engine/BasicShapes/Cube"));
	for (int32 I=0;I<3;++I)
	{
		UStaticMeshComponent* Cover=CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("TerrainCover%d"),I));
		Cover->SetupAttachment(GetBrushComponent());Cover->SetStaticMesh(Cube.Object);
		Cover->SetCollisionProfileName(TEXT("BlockAll"));Cover->SetMobility(EComponentMobility::Static);
		TerrainCovers.Add(Cover);
		UStaticMeshComponent* Ramp=CreateDefaultSubobject<UStaticMeshComponent>(*FString::Printf(TEXT("RuinAccess%d"),I));
		Ramp->SetupAttachment(GetBrushComponent());Ramp->SetStaticMesh(Cube.Object);
		Ramp->SetCollisionProfileName(TEXT("BlockAll"));Ramp->SetMobility(EComponentMobility::Static);
		AccessRamps.Add(Ramp);
	}
}

float AFGFieldRaidSite::GetServerTime() const
{
	if (const AGameStateBase* State=GetWorld()->GetGameState()) { return State->GetServerWorldTimeSeconds(); }
	return GetWorld()->GetTimeSeconds();
}

void AFGFieldRaidSite::BeginPlay()
{
	Super::BeginPlay();
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->RegisterPhaseActor(this); }
	OnRep_Covers();
	if (HasAuthority()) { SpawnBoss(); }
}

bool AFGFieldRaidSite::IsParticipant(const AShooterCharacter* Player) const
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	return IsValid(Player) && !Player->IsDead() && (!D || D->CanInteract(this,Player)) && FVector::DistSquared2D(Player->GetActorLocation(),GetActorLocation())<FMath::Square(ArenaRadius+2500);
}

TArray<AShooterCharacter*> AFGFieldRaidSite::GetLivingParticipants() const
{
	TArray<AShooterCharacter*> Players;
	for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It)
	{
		AShooterCharacter* Player=Cast<AShooterCharacter>((*It)->GetPawn());
		if (IsParticipant(Player)) { Players.Add(Player); }
	}
	return Players;
}

bool AFGFieldRaidSite::IsInActiveRaid(const AShooterCharacter* Player)
{
	if (!Player) { return false; }
	for (TActorIterator<AFGFieldRaidSite> It(Player->GetWorld());It;++It)
	{
		if (It->bEngaged && It->IsParticipant(Player)) { return true; }
	}
	return false;
}

void AFGFieldRaidSite::SpawnBoss()
{
	if (!HasAuthority() || !BossClass || IsValid(ActiveBoss)) { return; }
	BrokenCoverMask=0;OnRep_Covers();
	const float Scale=RegionIndex==1 ? 3.3f : RegionIndex==2 ? 2.8f : 3.1f;
	const FTransform Pose(FRotator(0,GetActorRotation().Yaw,0),GetActorLocation()+FVector(0,0,96*Scale+8),FVector(Scale));
	AFGFieldRaidBoss* Boss=GetWorld()->SpawnActorDeferred<AFGFieldRaidBoss>(BossClass,Pose,this,nullptr,ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn);
	if (!Boss) { return; }
	Boss->Site=this;Boss->Archetype=RegionIndex;Boss->CurrentHP=BossHealth;Boss->BossName=RaidName;
	Boss->WorldZoneIndex=ZoneIndex;Boss->WorldPhaseIndex=PhaseIndex;
	UGameplayStatics::FinishSpawningActor(Boss,Pose);
	Boss->SpawnDefaultController();
	Boss->OnPawnDeath.AddDynamic(this,&AFGFieldRaidSite::OnBossDied);
	ActiveBoss=Boss;
	ForceNetUpdate();
}

void AFGFieldRaidSite::Engage()
{
	if (!HasAuthority() || bEngaged || !IsValid(ActiveBoss) || ActiveBoss->CurrentHP<=0) { return; }
	bEngaged=true;EncounterStart=GetServerTime();EmptySince=-1;PeakParticipants=0;
	InitialDamageEvents.Reset();
	for (AShooterCharacter* Player:GetLivingParticipants()) { InitialDamageEvents.Add(Player,Player->GetHealthDamageEvents()); }
	ParticipantCount=PeakParticipants=InitialDamageEvents.Num();
	ForceNetUpdate();
}

void AFGFieldRaidSite::RegisterDamage(AShooterCharacter* Player)
{
	if (!IsParticipant(Player)) { return; }
	Engage();
	if (!InitialDamageEvents.Contains(Player)) { InitialDamageEvents.Add(Player,Player->GetHealthDamageEvents()); }
}

void AFGFieldRaidSite::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!HasAuthority()) { return; }
	const float Time=GetServerTime();
	if (!IsValid(ActiveBoss)) { ActiveBoss=nullptr; if (Time>=NextSpawnServerTime) { SpawnBoss(); } }
	const TArray<AShooterCharacter*> Players=GetLivingParticipants();
	ParticipantCount=Players.Num();
	if (!bEngaged && IsValid(ActiveBoss) && ActiveBoss->CurrentHP>0)
	{
		for (const AShooterCharacter* Player:Players)
		{
			if (FVector::DistSquared2D(GetActorLocation(),Player->GetActorLocation())<FMath::Square(4000.0f)) { Engage(); break; }
		}
	}
	if (!bEngaged) { return; }
	PeakParticipants=FMath::Max(PeakParticipants,Players.Num());
	for (AShooterCharacter* Player:Players)
	{
		if (!InitialDamageEvents.Contains(Player)) { InitialDamageEvents.Add(Player,Player->GetHealthDamageEvents()); }
	}
	if (Players.IsEmpty())
	{
		if (EmptySince<0) { EmptySince=Time; }
		if (Time-EmptySince>=8) { ResetEncounter(); }
	}
	else { EmptySince=-1; }
}

void AFGFieldRaidSite::OnBossDied()
{
	if (!HasAuthority()) { return; }
	LastClearSeconds=FMath::Max(.01f,GetServerTime()-EncounterStart);
	LastClearServerTime=GetServerTime();
	LastClearKind=PeakParticipants<=1 && InitialDamageEvents.Num()==1 ? 1 : 3;
	if (LastClearKind==1)
	{
		for (const auto& Pair:InitialDamageEvents)
		{
			if (Pair.Key.IsValid() && Pair.Key->GetHealthDamageEvents()==Pair.Value) { LastClearKind=2; }
		}
	}
	++ClearCount;bEngaged=false;
	NextSpawnServerTime=GetServerTime()+RespawnSeconds;
	OnRaidCleared.Broadcast(RegionIndex,FMath::Max(PeakParticipants,1),LastClearSeconds,LastClearKind);
	ForceNetUpdate();
}

void AFGFieldRaidSite::ResetEncounter()
{
	if (IsValid(ActiveBoss))
	{
		ActiveBoss->OnPawnDeath.RemoveAll(this);
		if (AController* Controller=ActiveBoss->GetController()) { Controller->UnPossess(); Controller->Destroy(); }
		ActiveBoss->Destroy();
	}
	ActiveBoss=nullptr;bEngaged=false;PeakParticipants=0;EmptySince=-1;InitialDamageEvents.Reset();
	BrokenCoverMask=0;OnRep_Covers();NextSpawnServerTime=GetServerTime()+1;
	ForceNetUpdate();
}

bool AFGFieldRaidSite::BreakCover(UPrimitiveComponent* Component)
{
	if (!HasAuthority() || RegionIndex!=0) { return false; }
	for (int32 I=0;I<TerrainCovers.Num();++I)
	{
		if (TerrainCovers[I]==Component && !(BrokenCoverMask&(1<<I)))
		{
			BrokenCoverMask|=1<<I;OnRep_Covers();ForceNetUpdate();return true;
		}
	}
	return false;
}

void AFGFieldRaidSite::OnRep_Covers()
{
	for (int32 I=0;I<TerrainCovers.Num();++I)
	{
		const bool Broken=(BrokenCoverMask&(1<<I))!=0;
		TerrainCovers[I]->SetHiddenInGame(Broken);
		TerrainCovers[I]->SetCollisionEnabled(Broken ? ECollisionEnabled::NoCollision : ECollisionEnabled::QueryAndPhysics);
	}
}

void AFGFieldRaidSite::BuildRaidNavigation()
{
	if (UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld())) { Nav->OnNavigationBoundsUpdated(this);Nav->Build(); }
}

bool AFGFieldRaidSite::HasRaidNavigation() const
{
	if (const UNavigationSystemV1* Nav=FNavigationSystem::GetCurrent<UNavigationSystemV1>(GetWorld()))
	{
		FNavLocation Point;return Nav->ProjectPointToNavigation(GetActorLocation(),Point,FVector(800,800,3000));
	}
	return false;
}

void AFGFieldRaidSite::EndPlay(const EEndPlayReason::Type Reason)
{
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->UnregisterPhaseActor(this); }
	if (HasAuthority() && IsValid(ActiveBoss))
	{
		ActiveBoss->OnPawnDeath.RemoveAll(this);
		if (AController* Controller=ActiveBoss->GetController()) { Controller->UnPossess();Controller->Destroy(); }
		ActiveBoss->Destroy();
	}
	Super::EndPlay(Reason);
}

void AFGFieldRaidSite::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AFGFieldRaidSite,ActiveBoss);DOREPLIFETIME(AFGFieldRaidSite,ParticipantCount);
	DOREPLIFETIME(AFGFieldRaidSite,PeakParticipants);DOREPLIFETIME(AFGFieldRaidSite,bEngaged);
	DOREPLIFETIME(AFGFieldRaidSite,NextSpawnServerTime);DOREPLIFETIME(AFGFieldRaidSite,LastClearServerTime);
	DOREPLIFETIME(AFGFieldRaidSite,LastClearSeconds);DOREPLIFETIME(AFGFieldRaidSite,LastClearKind);
	DOREPLIFETIME(AFGFieldRaidSite,ClearCount);DOREPLIFETIME(AFGFieldRaidSite,BrokenCoverMask);
	DOREPLIFETIME(AFGFieldRaidSite,PhaseIndex);
}
bool AFGFieldRaidSite::IsNetRelevantFor(const AActor* RealViewer,const AActor* ViewTarget,const FVector& SrcLocation) const
{
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && !D->IsVisibleTo(this,RealViewer)) { return false; }
	return Super::IsNetRelevantFor(RealViewer,ViewTarget,SrcLocation);
}
void AFGFieldRaidSite::InitializePhaseCopy(int32 Phase)
{
	PhaseIndex=Phase;ActiveBoss=nullptr;ParticipantCount=PeakParticipants=0;bEngaged=false;
	NextSpawnServerTime=0;LastClearServerTime=-1000;LastClearSeconds=0;LastClearKind=ClearCount=BrokenCoverMask=0;
	EmptySince=-1;EncounterStart=0;InitialDamageEvents.Reset();OnRaidCleared.Clear();
}
