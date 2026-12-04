#pragma once
#include "CoreMinimal.h"
#include "Subsystems/GameInstanceSubsystem.h"
#include "Tickable.h"
#include "World/FGRegionSessionTypes.h"
#include "FGLocalSessionSubsystem.generated.h"
class AShooterPlayerController;
class FJsonObject;

/** Explicit local test authority bridge. No credentials or tickets are persisted. */
UCLASS()
class PROJECTFG_API UFGLocalSessionSubsystem : public UGameInstanceSubsystem,public FTickableGameObject
{
	GENERATED_BODY()
public:
	bool IsEnabled() const;
	virtual UWorld* GetWorld() const override;
	virtual UWorld* GetTickableGameObjectWorld() const override { return GetWorld(); }
	virtual bool IsTickable() const override { return !IsTemplate() && GetWorld()!=nullptr; }
	virtual void Tick(float DeltaSeconds) override;
	virtual TStatId GetStatId() const override { RETURN_QUICK_DECLARE_CYCLE_STAT(UFGLocalSessionSubsystem,STATGROUP_Tickables); }
	void PartyAction(AShooterPlayerController* Player,const FString& Action,class APlayerState* Target=nullptr,bool Accept=false);
	bool BeginTravel(AShooterPlayerController* Player,int32 Region,int32 Zone,const FString& Endpoint);
	void Claim(const FString& Ticket,int32 Region,int32 Zone,TFunction<void(bool,FFGRegionTravelState,TSharedPtr<FJsonObject>)> Complete);
	void ApplyParty(AShooterPlayerController* Player,const TSharedPtr<FJsonObject>& Data);
	void PollSoon() { NextPoll=0; }
private:
	FGuid ServerId=FGuid::NewGuid();
	double NextPoll=0;
	bool bPolling=false;
	void Post(const FString& Path,TSharedRef<FJsonObject> Body,TFunction<void(bool,TSharedPtr<FJsonObject>)> Complete);
};
