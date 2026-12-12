#pragma once
#include "CoreMinimal.h"
#include "ShooterFeedbackHUD.h"
#include "FGWorldHUD.generated.h"

class UTexture2D;

UCLASS()
class PROJECTFG_API AFGWorldHUD : public AShooterFeedbackHUD
{
	GENERATED_BODY()
public:
	AFGWorldHUD();
	virtual void BeginPlay() override;
	virtual void DrawHUD() override;
	void SelectAtCursor();
	UFUNCTION(BlueprintCallable,Category="World|Party") void SelectPartyAtCursor();
private:
	UPROPERTY() TObjectPtr<UFont> MapFont;
	UPROPERTY() TObjectPtr<UTexture2D> ContinentTexture;
	UPROPERTY() TObjectPtr<UTexture2D> ActiveMinimapTexture;
	int32 MinimapRegion=INDEX_NONE;
	struct FMapHit { FBox2D Bounds; int32 Index; bool bRegion; };
	TArray<FMapHit> MapHits;
	void Text(const FString& Value,FVector2D Position,int32 Size,FLinearColor Color);
	void DrawWorldMap(class AFGWorldDirector* Director,class AShooterPlayerController* PC);
	void DrawLocalMinimap(class AFGWorldDirector* Director,class AShooterPlayerController* PC);
	float MinimapLeft=0;
	struct FPartyHit { FBox2D Bounds;int32 Action;TWeakObjectPtr<class APlayerState> Target; };
	TArray<FPartyHit> PartyHits;
	int32 PartyPage=0;
	bool bPartyRosterTab=false;
	void DrawPartyPanel(class AFGWorldDirector* Director,class AShooterPlayerController* PC);
	void DrawSessionOverlay(class AShooterPlayerController* PC);
};
