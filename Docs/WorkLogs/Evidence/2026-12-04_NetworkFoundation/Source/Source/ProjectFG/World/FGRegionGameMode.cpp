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
#include "Kismet/GameplayStatics.h"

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
	if (const int32* Zone=ArrivalZones.Find(Player);Zone && D && D->Zones.IsValidIndex(*Zone))
	{
		const FName Tag=D->Zones[*Zone].Id;
		ArrivalZones.Remove(Player);
		for (TActorIterator<APlayerStart> It(GetWorld());It;++It) { if (It->ActorHasTag(Tag)) { return *It; } }
	}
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

FString AFGRegionGameMode::InitNewPlayer(APlayerController* PC,const FUniqueNetIdRepl& UniqueId,const FString& Options,const FString& Portal)
{
	const FString Arrival=UGameplayStatics::ParseOption(Options,TEXT("FGZone"));
	int32 Zone=INDEX_NONE;
	if (!Arrival.IsEmpty())
	{
		const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
		if (!LexTryParseString(Zone,*Arrival) || !D || !D->Zones.IsValidIndex(Zone) || D->Zones[Zone].RegionIndex!=D->ActiveRegionIndex || D->Zones[Zone].bDedicatedRaidZone) { return TEXT("Invalid regional arrival"); }
	}
	// Super already selects and caches StartSpot during InitNewPlayer.
	// Make this connection's arrival available before that selection occurs.
	if (Zone!=INDEX_NONE) { ArrivalZones.Add(PC,Zone); }
	const FString Error=Super::InitNewPlayer(PC,UniqueId,Options,Portal);
	if (!Error.IsEmpty()) { ArrivalZones.Remove(PC); }
	return Error;
}
