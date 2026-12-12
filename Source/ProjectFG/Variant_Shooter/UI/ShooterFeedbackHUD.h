#pragma once

#include "CoreMinimal.h"
#include "GameFramework/HUD.h"
#include "ShooterFeedbackHUD.generated.h"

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
private:
	void DrawCharacterHealthBars();
};
