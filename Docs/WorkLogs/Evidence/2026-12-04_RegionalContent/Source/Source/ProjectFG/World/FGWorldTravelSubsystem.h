#pragma once
#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "World/FGWorldDirector.h"
#include "World/FGRegionSessionTypes.h"
#include "FGWorldTravelSubsystem.generated.h"

/** Standalone arrival state and explicitly enabled local regional test routing. */
UCLASS()
class PROJECTFG_API UFGWorldTravelSubsystem : public UGameInstanceSubsystem
{
	GENERATED_BODY()
public:
	int32 PendingZoneIndex=INDEX_NONE;
	TOptional<FFGRegionTravelState> PendingState;
	UPROPERTY() TArray<FFGPublicEvent> SavedPublicEvents;
	UPROPERTY() TArray<FFGPublicEvent> SavedRegionalActivities;
	/** Session-only completion guards survive standalone regional level loads. */
	UPROPERTY() TMap<uint64,int32> CompletedActivitySequences;
	double SessionStartSeconds=FPlatformTime::Seconds();
	float GetSessionTime() const { return float(FPlatformTime::Seconds()-SessionStartSeconds); }
	/** -FGLocalRegionPorts=17780,17781,17782; no route unless explicitly supplied. */
	FString GetLocalRegionServer(int32 RegionIndex) const;
};
