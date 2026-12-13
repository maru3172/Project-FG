// Copyright Epic Games, Inc. All Rights Reserved.

#pragma once

#include "CoreMinimal.h"
#include "GameFramework/PlayerController.h"
#include "ShooterWeaponTuning.h"
#include "World/FGRegionSessionTypes.h"
#include "ShooterPlayerController.generated.h"

class UInputMappingContext;
class AShooterCharacter;
class AShooterWeapon;
class UShooterBulletCounterUI;

/**
 *  Simple PlayerController for a first person shooter game
 *  Manages input mappings
 *  Respawns the player pawn when it's destroyed
 */
UCLASS(abstract, config="Game")
class PROJECTFG_API AShooterPlayerController : public APlayerController
{
	GENERATED_BODY()
	
protected:

	/** Input mapping contexts for this player */
	UPROPERTY(EditAnywhere, Category="Input|Input Mappings")
	TArray<UInputMappingContext*> DefaultMappingContexts;

	/** Input Mapping Contexts */
	UPROPERTY(EditAnywhere, Category="Input|Input Mappings")
	TArray<UInputMappingContext*> MobileExcludedMappingContexts;

	/** Mobile controls widget to spawn */
	UPROPERTY(EditAnywhere, Category="Input|Touch Controls")
	TSubclassOf<UUserWidget> MobileControlsWidgetClass;

	/** Pointer to the mobile controls widget */
	UPROPERTY()
	TObjectPtr<UUserWidget> MobileControlsWidget;

	/** If true, the player will use UMG touch controls even if not playing on mobile platforms */
	UPROPERTY(EditAnywhere, Config, Category = "Input|Touch Controls")
	bool bForceTouchControls = false;

	/** Character class to respawn when the possessed pawn is destroyed */
	UPROPERTY(EditAnywhere, Category="Shooter|Respawn")
	TSubclassOf<AShooterCharacter> CharacterClass;

	/** Type of bullet counter UI widget to spawn */
	UPROPERTY(EditAnywhere, Category="Shooter|UI")
	TSubclassOf<UShooterBulletCounterUI> BulletCounterUIClass;

	/** Tag to grant the possessed pawn to flag it as the player */
	UPROPERTY(EditAnywhere, Category="Shooter|Player")
	FName PlayerPawnTag = FName("Player");

	/** Pointer to the bullet counter UI widget */
	UPROPERTY()
	TObjectPtr<UShooterBulletCounterUI> BulletCounterUI;

	/** Team ID for this player */
	uint8 TeamByte = 0;

	/** Tags that identify each team for PlayerStart selection upon respawning */
	UPROPERTY(EditAnywhere, Category="Shooter|Team")
	TArray<FName> TeamTags;

	UPROPERTY(EditDefaultsOnly, Category="World|Map") bool bOpenWorldMapOnBeginPlay=false;

protected:

	/** Gameplay Initialization */
	virtual void BeginPlay() override;

	/** Initialize input bindings */
	virtual void SetupInputComponent() override;
	virtual void PlayerTick(float DeltaSeconds) override;

	/** Pawn initialization */
	virtual void OnPossess(APawn* InPawn) override;

	/** Called if the possessed pawn is destroyed */
	UFUNCTION()
	void OnPawnDestroyed(AActor* DestroyedActor);

	/** Called when the bullet count on the possessed pawn is updated */
	UFUNCTION()
	void OnBulletCountUpdated(int32 MagazineSize, int32 Bullets);

	/** Called when the possessed pawn is damaged */
	UFUNCTION()
	void OnPawnDamaged(float LifePercent);

	/** Returns true if the player should use UMG touch controls */
	bool ShouldUseTouchControls() const;

public:

	/** Assigns a team ID to this player */
	void SetTeam(uint8 Team);
	UFUNCTION(BlueprintPure,Category="Shooter|UI") UShooterBulletCounterUI* GetBulletCounterUI() const { return BulletCounterUI; }
	UFUNCTION(BlueprintPure,Category="World|Phases") bool IsActorHiddenFromView(AActor* Actor) const { return HiddenActors.Contains(Actor); }
	UFUNCTION(BlueprintCallable,Category="World|Party") void RequestPartyInvite(APlayerState* Target);
	UFUNCTION(BlueprintCallable,Category="World|Party") void RespondToPartyInvite(bool bAccept);
	UFUNCTION(BlueprintCallable,Category="World|Party") void LeaveParty();
	UFUNCTION(BlueprintCallable,Category="World|Activities") void RequestActivityInteraction();
	UFUNCTION(Server,Reliable) void ServerInteractWithActivity();
	UPROPERTY(BlueprintReadOnly,Category="World|Party") TObjectPtr<APlayerState> PendingPartyInviter;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="World|Session") FGuid SessionPlayerId;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="World|Party") FGuid SessionPartyId;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="World|Party") FGuid SessionPartyLeaderId;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="World|Party") TArray<FFGPartyRosterEntry> PartyRoster;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="World|Party") FString PartyInviteName;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="World|Session") bool bRegionTravelPending=false;
	TOptional<FFGRegionTravelState> ArrivalState;
	UFUNCTION(Client,Reliable) void ClientSessionNotice(const FText& Message);
	void CompleteRegionTravelPreparation(bool Success) { ClientWorldTravelFinished(Success); }
	UFUNCTION(BlueprintCallable,Category="World|Party") void TogglePartyPanel();
	UFUNCTION(BlueprintPure,Category="World|Party") bool IsPartyPanelOpen() const { return bPartyPanelOpen; }
	UFUNCTION(BlueprintCallable, Category="Weapon Tuning") void ToggleWeaponTuningPanel();
	UFUNCTION(BlueprintPure, Category="Weapon Tuning") bool IsWeaponTuningPanelOpen() const { return bWeaponTuningPanelOpen; }
	const AShooterWeapon* GetWeaponBeingTuned() const { return WeaponBeingTuned.Get(); }
	void RequestWeaponTuning(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate, int32 PreviousExclusion);
	FText SessionNotice;
	float NoticeUntil=0;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;

	UFUNCTION(BlueprintCallable, Category="World|Map") void ToggleWorldMap();
	UFUNCTION(BlueprintCallable, Category="World|Map") void ShowWorldOverview();
	UFUNCTION(BlueprintCallable, Category="World|Map") void ShowCurrentRegion();
	UFUNCTION(BlueprintCallable, Category="World|Map") void BrowsePreviousRegion();
	UFUNCTION(BlueprintCallable, Category="World|Map") void BrowseNextRegion();
	UFUNCTION(BlueprintCallable, Category="World|Map") void SelectMapRegion(int32 RegionIndex);
	UFUNCTION(BlueprintCallable, Category="World|Map") void RequestWorldTravel(int32 ZoneIndex);
	UFUNCTION(BlueprintPure, Category="World|Map") bool IsWorldMapOpen() const { return bWorldMapOpen; }
	UFUNCTION(BlueprintPure, Category="World|Map") int32 GetMapRegion() const { return MapRegion; }
	UFUNCTION(BlueprintPure, Category="World|Map") float GetMapZoom() const { return MapZoom; }
	UFUNCTION(BlueprintPure, Category="World|Map") float GetMapMinimumZoom() const;
	UFUNCTION(BlueprintPure, Category="World|Map") float GetMapMaximumZoom() const;
	UFUNCTION(BlueprintPure, Category="World|Map") FVector2D GetMapPan() const { return MapPan; }
	UFUNCTION(BlueprintCallable, Category="World|Map") void ChangeMapZoom(float Steps);
	UFUNCTION(BlueprintCallable, Category="World|Map") void PanWorldMap(FVector2D ScreenDelta);
	UFUNCTION(BlueprintCallable, Category="World|Map") void FitWorldMap();

private:
	float LastLifePercent=1.0f;
	bool bWorldMapOpen = false;
	int32 MapRegion = INDEX_NONE;
	float LastWorldTravelTime = -10;
	float MapZoom=1;
	FVector2D MapPan=FVector2D::ZeroVector;
	FVector2D LastMapMouse=FVector2D::ZeroVector;
	bool bDraggingMap=false;
	void InitializeRegionalMapView();
	void ClampMapPan();
	void ZoomMapIn() { ChangeMapZoom(1); }
	void ZoomMapOut() { ChangeMapZoom(-1); }
	void BeginMapDrag();
	void EndMapDrag() { bDraggingMap=false; }
	void CloseWorldMap();
	void ClickWorldMap();
	UFUNCTION(Server, Reliable) void ServerTravelToWorldSpawn(int32 ZoneIndex);
	UFUNCTION(Client, Reliable) void ClientWorldTravelFinished(bool bSuccess);
	UFUNCTION(Server,Reliable) void ServerInviteToParty(APlayerState* Target);
	UFUNCTION(Server,Reliable) void ServerRespondToPartyInvite(bool bAccept);
	UFUNCTION(Server,Reliable) void ServerLeaveParty();
	UFUNCTION(Client,Reliable) void ClientPartyInvitation(APlayerState* Inviter);
	float LastPartyInviteTime=-10;
	bool bPartyPanelOpen=false;
	TWeakObjectPtr<AShooterCharacter> LocalObservedPawn;
	TWeakObjectPtr<UShooterBulletCounterUI> LocalObservedHealthUI;
	void RestoreArrivalWhenReady();

	bool bWeaponTuningPanelOpen = false;
	double LastWeaponTuningRequestTime = -10.0;
	TWeakObjectPtr<AShooterCharacter> TuningPawn;
	TWeakObjectPtr<AShooterWeapon> WeaponBeingTuned;
	void CloseWeaponTuningPanel();
	void FocusPreviousTuningControl();
	void FocusNextTuningControl();
	void ConfirmTuningControl();
	UFUNCTION(Server, Reliable)
	void ServerApplyWeaponTuning(AShooterWeapon* Weapon, EShooterWeaponTuningAction Action, int32 Column,
		int32 Candidate, int32 PreviousExclusion, int32 ExpectedRevision);
};
