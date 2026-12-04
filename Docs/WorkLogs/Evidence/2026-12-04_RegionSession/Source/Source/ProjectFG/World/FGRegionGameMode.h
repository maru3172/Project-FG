#pragma once
#include "CoreMinimal.h"
#include "ShooterGameMode.h"
#include "World/FGRegionSessionTypes.h"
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
	virtual void PreLoginAsync(const FString& Options,const FString& Address,const FUniqueNetIdRepl& UniqueId,const FOnPreLoginCompleteDelegate& OnComplete) override;
private:
	TMap<TWeakObjectPtr<AController>,int32> ArrivalZones;
	struct FAdmission { FFGRegionTravelState State;TSharedPtr<class FJsonObject> Party;double Expires=0; };
	TMap<FString,FAdmission> Admissions;
};
