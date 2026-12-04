#include "World/FGPublicEventSite.h"
#include "World/FGWorldDirector.h"
#include "Components/StaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/TextRenderComponent.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "ShooterCharacter.h"
#include "Kismet/GameplayStatics.h"
#include "Net/UnrealNetwork.h"
#include "UObject/ConstructorHelpers.h"
#include "World/FGRegionalActivity.h"
#include "EngineUtils.h"

AFGPublicEventSite::AFGPublicEventSite()
{
	PrimaryActorTick.bCanEverTick=true;
	PrimaryActorTick.TickInterval=.25f;
	bReplicates=true;
	bAlwaysRelevant=true;
	Signal=CreateDefaultSubobject<UStaticMeshComponent>(TEXT("Signal"));
	SetRootComponent(Signal);
	static ConstructorHelpers::FObjectFinder<UStaticMesh> Shape(TEXT("/Engine/BasicShapes/Cylinder"));
	Signal->SetStaticMesh(Shape.Object);
	Signal->SetRelativeScale3D(FVector(.4f,.4f,6));
	Signal->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Light=CreateDefaultSubobject<UPointLightComponent>(TEXT("SignalLight"));
	Light->SetupAttachment(Signal);
	Light->SetAbsolute(false,false,true);
	Light->SetLightColor(FLinearColor(1,.6f,.15f));
	Light->SetIntensity(15000);
	Light->SetAttenuationRadius(4000);
	Label=CreateDefaultSubobject<UTextRenderComponent>(TEXT("SignalLabel"));
	Label->SetupAttachment(Signal);
	Label->SetAbsolute(false,false,true);
	Label->SetWorldSize(65);
	Label->SetRelativeLocation(FVector(0,0,65));
	Label->SetHorizontalAlignment(EHorizTextAligment::EHTA_Center);
}

float AFGPublicEventSite::GetProgress(int32 PhaseIndex) const
{
	if (const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && D->bRegionalActivitiesEnabled)
	{
		for (TActorIterator<AFGRegionalActivity> It(GetWorld());It;++It) { if (It->bPublic && It->ZoneIndex==ZoneIndex && It->PhaseIndex==PhaseIndex) { return It->State==EFGActivityState::Completed ? 1 : It->Progress; } }
		return 0;
	}
	for (const auto& P : PhaseProgress) { if (P.PhaseIndex==PhaseIndex) { return P.Progress; } }
	return 0;
}

void AFGPublicEventSite::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (D && D->bRegionalActivitiesEnabled)
	{
		if (Signal) { Signal->SetVisibility(false); }if (Light) { Light->SetVisibility(false); }if (Label) { Label->SetVisibility(false); }return;
	}
	const bool bActive=D && D->IsEventActive(ZoneIndex);
	if (GetNetMode()!=NM_DedicatedServer)
	{
		if (Signal) { Signal->SetVisibility(bActive); }
		if (Light) { Light->SetVisibility(bActive); }
		if (Label) { Label->SetVisibility(bActive); }
	}
	if (!bActive) { return; }
	if (HasAuthority())
	{
		for (const auto& Event : D->PublicEvents)
		{
			if (Event.ZoneIndex==ZoneIndex && EventSequence!=Event.Sequence) { EventSequence=Event.Sequence; PhaseProgress.Reset(); }
		}
		TMap<int32,int32> Participants;
		for (auto It=GetWorld()->GetPlayerControllerIterator(); It; ++It)
		{
			APlayerController* PC=It->Get();
			const AShooterCharacter* Player=PC ? Cast<AShooterCharacter>(PC->GetPawn()) : nullptr;
			if (Player && !Player->IsDead() && D->GetPlayerZone(PC)==ZoneIndex && FVector::DistSquared2D(Player->GetActorLocation(),GetActorLocation())<FMath::Square(CaptureRadius))
			{
				++Participants.FindOrAdd(D->GetPlayerPhase(PC));
			}
		}
		for (const auto& Pair : Participants)
		{
			FFGEventPhaseProgress* Progress=PhaseProgress.FindByPredicate([&Pair](const FFGEventPhaseProgress& P){return P.PhaseIndex==Pair.Key;});
			if (!Progress) { Progress=&PhaseProgress.AddDefaulted_GetRef(); Progress->PhaseIndex=Pair.Key; }
			Progress->Progress=FMath::Min(1.0f,Progress->Progress+DeltaSeconds*FMath::Min(Pair.Value,3)/FMath::Max(CaptureSeconds,1.0f));
		}
	}
	if (APlayerController* PC=UGameplayStatics::GetPlayerController(this,0);PC && PC->IsLocalController() && Label)
	{
		const float Progress=GetProgress(D->GetPlayerPhase(PC));
		// The HUD uses the localized label; world text keeps a compact numeric cue.
		Label->SetText(FText::FromString(Progress>=1 ? TEXT("SIGNAL SECURED") : FString::Printf(TEXT("PUBLIC SIGNAL  %d%%"),FMath::RoundToInt(Progress*100))));
		if (PC->PlayerCameraManager) { Label->SetWorldRotation((PC->PlayerCameraManager->GetCameraLocation()-Label->GetComponentLocation()).Rotation()); }
	}
}

void AFGPublicEventSite::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME(AFGPublicEventSite,EventSequence);
	DOREPLIFETIME(AFGPublicEventSite,PhaseProgress);
}
