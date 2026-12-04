#pragma once
#include "CoreMinimal.h"
#include "FGRegionSessionTypes.generated.h"

USTRUCT(BlueprintType)
struct FFGPartyRosterEntry
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) FGuid PlayerId;
	UPROPERTY(BlueprintReadOnly) FString DisplayName;
	UPROPERTY(BlueprintReadOnly) int32 RegionIndex=INDEX_NONE;
};

/** Only authority captures/applies this snapshot; clients supply no state values. */
struct FFGRegionTravelState
{
	FGuid PlayerId;
	float Health=0;
	float RecoveryDelay=0;
	int32 Slot=0;
	TArray<int32> Ammo;
	TArray<int32> Profiles;
};
