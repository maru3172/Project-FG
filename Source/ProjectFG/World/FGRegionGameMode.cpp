#include "World/FGRegionGameMode.h"
#include "World/FGWorldHUD.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/Pawn.h"
#include "UObject/ConstructorHelpers.h"
#include "World/FGWorldDirector.h"
#include "World/FGWorldTravelSubsystem.h"
#include "GameFramework/PlayerStart.h"
#include "EngineUtils.h"
#include "Engine/GameInstance.h"

AFGRegionGameMode::AFGRegionGameMode()
{
	HUDClass=AFGWorldHUD::StaticClass();
	static ConstructorHelpers::FClassFinder<APawn> PawnBlueprint(TEXT("/Game/Variant_Shooter/Blueprints/BP_ShooterCharacter"));
	static ConstructorHelpers::FClassFinder<APlayerController> ControllerBlueprint(TEXT("/Game/Variant_Shooter/Blueprints/BP_ShooterPlayerController"));
	DefaultPawnClass=PawnBlueprint.Class;
	PlayerControllerClass=ControllerBlueprint.Class;
}

AActor* AFGRegionGameMode::ChoosePlayerStart_Implementation(AController* Player)
{
	AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	UFGWorldTravelSubsystem* Travel=GetGameInstance()->GetSubsystem<UFGWorldTravelSubsystem>();
	if (D && D->Zones.IsValidIndex(Travel->PendingZoneIndex) && D->Zones[Travel->PendingZoneIndex].RegionIndex==D->ActiveRegionIndex)
	{
		const FName Tag=D->Zones[Travel->PendingZoneIndex].Id;
		for (TActorIterator<APlayerStart> It(GetWorld()); It; ++It)
		{
			if (It->ActorHasTag(Tag)) { Travel->PendingZoneIndex=INDEX_NONE; return *It; }
		}
	}
	return Super::ChoosePlayerStart_Implementation(Player);
}
