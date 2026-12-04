#pragma once

#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "World/FGRegionalActivity.h"
#include "FGWorldDirector.generated.h"
struct FCollisionQueryParams;

class APlayerController;
class APawn;
class APlayerState;
class UTexture2D;

USTRUCT(BlueprintType)
struct FFGRegionDefinition
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FText Name;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FText Description;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector2D Minimum = FVector2D::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector2D Maximum = FVector2D::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FLinearColor Color = FLinearColor::White;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) TObjectPtr<UTexture2D> MapTexture;
	/** Overview includes surrounding relief beyond the playable silhouette. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector2D MapMinimum=FVector2D::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector2D MapMaximum=FVector2D::ZeroVector;
	/** Crisp local cartography; load only the active region's extra texture. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly) TSoftObjectPtr<UTexture2D> MinimapTexture;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) TArray<FVector2D> Boundary;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FName LevelName;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector RaidLocation=FVector::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FText RaidName;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FText RaidArenaName;
};

USTRUCT(BlueprintType)
struct FFGZoneDefinition
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FName Id;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FText Name;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) int32 RegionIndex = 0;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector2D Minimum = FVector2D::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector2D Maximum = FVector2D::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector SpawnLocation = FVector::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector EventLocation = FVector::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) TArray<int32> Neighbors;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) TArray<FVector2D> Boundary;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector2D LabelLocation=FVector2D::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) bool bDedicatedRaidZone=false;
	/** Cut the dedicated basin out of the original patrol ownership polygon. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly) TArray<FVector2D> ExcludedBoundary;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FText TerrainDescription;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) float AreaSquareMeters=0;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FVector BossLocation=FVector::ZeroVector;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) FText BossName;
};

USTRUCT(BlueprintType)
struct FFGWorldRoad
{
	GENERATED_BODY()
	UPROPERTY(EditAnywhere, BlueprintReadOnly) int32 FromZone = 0;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) int32 ToZone = 0;
	UPROPERTY(EditAnywhere, BlueprintReadOnly) TArray<FVector> Points;
};

USTRUCT(BlueprintType)
struct FFGPhaseMember
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) TObjectPtr<APlayerState> Player;
	UPROPERTY(BlueprintReadOnly) int32 ZoneIndex = INDEX_NONE;
	UPROPERTY(BlueprintReadOnly) int32 PhaseIndex = 0;
	UPROPERTY(BlueprintReadOnly) TObjectPtr<APlayerState> PartyLeader;
	UPROPERTY(BlueprintReadOnly) FGuid PartyId;
	UPROPERTY(BlueprintReadOnly) FGuid SessionPlayerId;
};

USTRUCT(BlueprintType)
struct FFGPublicEvent
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) int32 RegionIndex = 0;
	UPROPERTY(BlueprintReadOnly) int32 ZoneIndex = INDEX_NONE;
	UPROPERTY(BlueprintReadOnly) float StartTime = 0;
	UPROPERTY(BlueprintReadOnly) float EndTime = 0;
	UPROPERTY(BlueprintReadOnly) int32 Sequence = 0;
	UPROPERTY(BlueprintReadOnly) EFGActivityKind ActivityKind=EFGActivityKind::Signal;
	UPROPERTY(BlueprintReadOnly) bool bActivitySelected=false;
};

/** Server authority for geography, bounded zone populations and public event clocks.
 * Terrain and roads are persistent; changing zones never teleports a walking pawn.
 */
UCLASS()
class PROJECTFG_API AFGWorldDirector : public AActor
{
	GENERATED_BODY()
public:
	AFGWorldDirector();
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="World") TArray<FFGRegionDefinition> Regions;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="World") TArray<FFGZoneDefinition> Zones;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="World") TArray<FFGWorldRoad> Roads;
	/** INDEX_NONE is the atlas entry scene. A regional level contains only its own terrain. */
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="World") int32 ActiveRegionIndex=INDEX_NONE;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="World|Phases", meta=(ClampMin="1",ClampMax="20")) int32 MaxPlayersPerPhase = 20;
	UPROPERTY(EditAnywhere, Category="World|Events", meta=(ClampMin="10")) float EventInterval = 240;
	UPROPERTY(EditAnywhere, Category="World|Events", meta=(ClampMin="5")) float EventDuration = 120;
	UPROPERTY(EditAnywhere, BlueprintReadOnly, Category="World|Activities") bool bRegionalActivitiesEnabled=true;
	UPROPERTY(EditAnywhere, Category="World|Activities",meta=(ClampMin="10")) float RegionalActivityInterval=300;
	UPROPERTY(EditAnywhere, Category="World|Activities",meta=(ClampMin="5")) float RegionalActivityDuration=180;
	UPROPERTY(EditAnywhere, Category="World|Events") TArray<EFGActivityKind> PublicActivityPool={EFGActivityKind::Signal,EFGActivityKind::Hunt,EFGActivityKind::Sweep};
	UPROPERTY(ReplicatedUsing=OnRep_Members, BlueprintReadOnly, Category="World|Phases") TArray<FFGPhaseMember> Members;
	UPROPERTY(Replicated, BlueprintReadOnly, Category="World|Events") TArray<FFGPublicEvent> PublicEvents;
	UPROPERTY(Replicated, BlueprintReadOnly, Category="World|Activities") TArray<FFGPublicEvent> RegionalActivities;

	static AFGWorldDirector* Find(const UWorld* World);
	UFUNCTION(BlueprintPure) int32 FindZoneAtLocation(FVector Location) const;
	UFUNCTION(BlueprintPure) int32 GetPlayerZone(APlayerController* Player) const;
	UFUNCTION(BlueprintPure) int32 GetPlayerPhase(APlayerController* Player) const;
	UFUNCTION(BlueprintPure) int32 GetPhasePopulation(int32 ZoneIndex, int32 PhaseIndex) const;
	UFUNCTION(BlueprintPure) bool AreZonesAdjacent(int32 A, int32 B) const;
	UFUNCTION(BlueprintPure) bool IsEventActive(int32 ZoneIndex) const;
	UFUNCTION(BlueprintPure) bool IsRegionalActivityActive(int32 ZoneIndex) const;
	UFUNCTION(BlueprintPure) int32 GetRotationZone(int32 RegionIndex,int32 Sequence) const;
	UFUNCTION(BlueprintPure) float GetWorldTime() const;
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly) bool TravelToSpawn(APlayerController* Player, int32 ZoneIndex);
	UFUNCTION(BlueprintCallable, BlueprintAuthorityOnly) void RefreshMembership();
	bool InviteToParty(APlayerController* Inviter,APlayerState* Target);
	bool RespondToPartyInvite(APlayerController* Player,bool bAccept);
	void LeaveParty(APlayerController* Player);
	bool ResolvePhase(const AActor* Actor,int32& Zone,int32& Phase) const;
	bool CanInteract(const AActor* Source,const AActor* Target) const;
	bool IsVisibleTo(const AActor* Subject,const AActor* Viewer) const;
	void RegisterPhaseActor(AActor* Actor);
	void MarkPhaseDirty() { bPhaseCollisionDirty=true; }
	void UnregisterPhaseActor(AActor* Actor);
	void IgnoreOtherPhases(FCollisionQueryParams& Params,const AActor* Source) const;
	void UpdatePhasePresentation();
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;
private:
	UFUNCTION() void OnRep_Members();
	UPROPERTY(Transient) TSet<TObjectPtr<AActor>> PhaseActors;
	TMap<TWeakObjectPtr<class UPrimitiveComponent>,TSet<TWeakObjectPtr<AActor>>> PhaseIgnoredActors;
	TMap<TWeakObjectPtr<APlayerController>,TSet<TWeakObjectPtr<AActor>>> PhaseHiddenActors;
	TSet<uint64> CreatedPhaseContent;
	bool bPhaseCollisionDirty=true;
	void RefreshPhaseCollision();
	void EnsurePhaseContent();
	void EnsureRegionalActivities();
	TSet<uint64> CreatedActivities;
	TMap<int32,FVector> ActivityAnchors;
	float NextActivitySearchTime=0;
	void ReconcileParties();
	TMap<TWeakObjectPtr<APlayerState>,TWeakObjectPtr<APlayerState>> PartyInvitations;
	TMap<TWeakObjectPtr<APawn>,FVector> LastSafeLocations;
	UPROPERTY(Replicated) float WorldTimeOffset=0;
	int32 AllocatePhase(int32 ZoneIndex) const;
	void Assign(APlayerController* Player, int32 ZoneIndex);
};
