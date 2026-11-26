#pragma once
#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "World/FGWorldDirector.h"
#include "FGWorldTravelSubsystem.generated.h"

/** Destination survives replacing the regional world during standalone travel. */
UCLASS()
class PROJECTFG_API UFGWorldTravelSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()
public:
	int32 PendingZoneIndex=INDEX_NONE;
	UPROPERTY() TArray<FFGPublicEvent> SavedPublicEvents;
	double SessionStartSeconds=FPlatformTime::Seconds();
	float GetSessionTime() const { return float(FPlatformTime::Seconds()-SessionStartSeconds); }
};
