#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "ShooterFeedbackHUD.generated.h"

class AShooterPlayerController;
class AShooterWeapon;

/** Compact reticle, confirmed-hit feedback and magazine-swap rhythm. */
UCLASS()
class PROJECTFG_API AShooterFeedbackHUD : public AHUD
{
	GENERATED_BODY()
	UPROPERTY()
	TObjectPtr<UFont> NumberFont;
public:
	AShooterFeedbackHUD();
	virtual void BeginPlay() override;
	virtual void DrawHUD() override;
	void ResetWeaponTuningControls();
	void MoveWeaponTuningFocus(int32 Direction);
	void ConfirmWeaponTuningFocus();
	UFUNCTION(BlueprintCallable, Category="Weapon Tuning") void SelectWeaponTuningAtCursor();
private:
	enum class ETuningControl : uint8 { Close, Lock, Candidate, ApplySelection, Roll };
	struct FTuningHit
	{
		FBox2D Bounds;
		ETuningControl Control;
		int32 Column;
		int32 Candidate;
		bool bEnabled;
	};
	TArray<FTuningHit> TuningHits;
	int32 TuningFocus = INDEX_NONE;
	int32 SelectedTuningColumn = INDEX_NONE;
	int32 SelectedTuningCandidate = INDEX_NONE;
	int32 ExclusionToReplace = INDEX_NONE;
	void DrawWeaponTuningPanel(const AShooterWeapon& Weapon);
	void ActivateTuningControl(const FTuningHit& Hit);
	void DrawCharacterHealthBars();
};
