#pragma once
#include "CoreMinimal.h"
#include "ShooterGameMode.h"
#include "FGRegionGameMode.generated.h"

/** Regional prototype defaults are native so Blueprint duplication cannot reset them. */
UCLASS()
class PROJECTFG_API AFGRegionGameMode : public AShooterGameMode
{
	GENERATED_BODY()
public:
	AFGRegionGameMode();
	virtual AActor* ChoosePlayerStart_Implementation(AController* Player) override;
	virtual FString InitNewPlayer(APlayerController* NewPlayerController,const FUniqueNetIdRepl& UniqueId,const FString& Options,const FString& Portal=TEXT("")) override;
private:
	TMap<TWeakObjectPtr<AController>,int32> ArrivalZones;
};
