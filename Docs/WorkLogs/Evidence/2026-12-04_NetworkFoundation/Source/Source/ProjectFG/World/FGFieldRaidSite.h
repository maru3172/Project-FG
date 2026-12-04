#pragma once
#include "CoreMinimal.h"
#include "NavMesh/NavMeshBoundsVolume.h"
#include "FGFieldRaidSite.generated.h"

class AFGFieldRaidBoss;
class AShooterCharacter;
class UBoxComponent;
class UStaticMeshComponent;
class UPrimitiveComponent;

DECLARE_DYNAMIC_MULTICAST_DELEGATE_FourParams(FFGFieldRaidCleared,int32,Region,int32,Players,float,Seconds,int32,ClearKind);

/** Public, walk-in encounter. Navigation also covers its continuous approach. */
UCLASS()
class PROJECTFG_API AFGFieldRaidSite : public ANavMeshBoundsVolume
{
	GENERATED_BODY()
public:
	AFGFieldRaidSite();
	virtual void Tick(float DeltaSeconds) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& Out) const override;
	UPROPERTY(VisibleAnywhere,BlueprintReadOnly) TObjectPtr<UBoxComponent> NavigationBounds;
	UPROPERTY(VisibleAnywhere,BlueprintReadOnly) TArray<TObjectPtr<UStaticMeshComponent>> TerrainCovers;
	UPROPERTY(VisibleAnywhere,BlueprintReadOnly) TArray<TObjectPtr<UStaticMeshComponent>> AccessRamps;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") int32 RegionIndex=0;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") int32 ZoneIndex=0;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="World|Phase") int32 PhaseIndex=0;
	void InitializePhaseCopy(int32 Phase);
	virtual bool IsNetRelevantFor(const AActor* RealViewer,const AActor* ViewTarget,const FVector& SrcLocation) const override;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") FText ArenaName;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") FText RaidName;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") TSubclassOf<AFGFieldRaidBoss> BossClass;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") float ArenaRadius=6500;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") float BossHealth=14000;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") float RespawnSeconds=120;
	UPROPERTY(EditAnywhere,BlueprintReadOnly,Category="Raid") FVector ApproachLocation;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") TObjectPtr<AFGFieldRaidBoss> ActiveBoss;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") int32 ParticipantCount=0;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") int32 PeakParticipants=0;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") bool bEngaged=false;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") float NextSpawnServerTime=0;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") float LastClearServerTime=-1000;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") float LastClearSeconds=0;
	/** 1=solo, 2=solo without receiving any damage, 3=cooperative clear. */
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") int32 LastClearKind=0;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") int32 ClearCount=0;
	UPROPERTY(ReplicatedUsing=OnRep_Covers,BlueprintReadOnly,Category="Raid") int32 BrokenCoverMask=0;
	UPROPERTY(BlueprintAssignable,Category="Raid") FFGFieldRaidCleared OnRaidCleared;
	UFUNCTION(BlueprintPure,Category="Raid") bool IsParticipant(const AShooterCharacter* Player) const;
	UFUNCTION(BlueprintPure,Category="Raid") float GetServerTime() const;
	UFUNCTION(BlueprintCallable,CallInEditor,Category="Raid") void BuildRaidNavigation();
	UFUNCTION(BlueprintPure,Category="Raid") bool HasRaidNavigation() const;
	static bool IsInActiveRaid(const AShooterCharacter* Player);
	TArray<AShooterCharacter*> GetLivingParticipants() const;
	void Engage();
	void RegisterDamage(AShooterCharacter* Player);
	bool BreakCover(UPrimitiveComponent* Component);
protected:
	virtual void BeginPlay() override;
private:
	void SpawnBoss();
	void ResetEncounter();
	UFUNCTION() void OnBossDied();
	UFUNCTION() void OnRep_Covers();
	float EmptySince=-1;
	float EncounterStart=0;
	TMap<TWeakObjectPtr<AShooterCharacter>,int32> InitialDamageEvents;
};
