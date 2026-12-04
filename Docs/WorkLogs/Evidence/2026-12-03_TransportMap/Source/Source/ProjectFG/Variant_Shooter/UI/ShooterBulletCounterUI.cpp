// Copyright Epic Games, Inc. All Rights Reserved.


#include "ShooterBulletCounterUI.h"
#include "Blueprint/WidgetTree.h"
#include "Components/ProgressBar.h"

void UShooterBulletCounterUI::NativeConstruct()
{
	Super::NativeConstruct();
	LifeBars.Reset();
	TArray<UWidget*> Widgets;WidgetTree->GetAllWidgets(Widgets);TArray<UProgressBar*> AllBars;
	for (UWidget* Widget:Widgets)
	{
		if (UProgressBar* Bar=Cast<UProgressBar>(Widget))
		{
			AllBars.Add(Bar);if (Bar->GetName().Contains(TEXT("Life")) || Bar->GetName().Contains(TEXT("Health"))) { LifeBars.Add(Bar); }
		}
	}
	if (LifeBars.IsEmpty() && AllBars.Num()==1) { LifeBars.Add(AllBars[0]); }
	// The native feedback HUD draws the outline icon, numeric ammo and reticle.
	// Keep the existing health bar and damage overlay in this widget.
	for (const FName Name : { FName(TEXT("SizeBox_1")), FName(TEXT("Image_58")) })
	{
		if (UWidget* Widget = GetWidgetFromName(Name)) { Widget->SetVisibility(ESlateVisibility::Collapsed); }
	}
}
void UShooterBulletCounterUI::UpdateHealthOnly(float LifePercent)
{
	for (UProgressBar* Bar:LifeBars) { if (IsValid(Bar)) { Bar->SetPercent(FMath::Clamp(LifePercent,0.0f,1.0f)); } }
}
float UShooterBulletCounterUI::GetDisplayedLifePercent() const { return LifeBars.IsEmpty() ? -1.0f : LifeBars[0]->GetPercent(); }

