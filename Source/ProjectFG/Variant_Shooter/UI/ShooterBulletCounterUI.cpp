// Copyright Epic Games, Inc. All Rights Reserved.


#include "ShooterBulletCounterUI.h"

void UShooterBulletCounterUI::NativeConstruct()
{
	Super::NativeConstruct();
	// The native feedback HUD draws the outline icon, numeric ammo and reticle.
	// Keep the existing health bar and damage overlay in this widget.
	for (const FName Name : { FName(TEXT("SizeBox_1")), FName(TEXT("Image_58")) })
	{
		if (UWidget* Widget = GetWidgetFromName(Name)) { Widget->SetVisibility(ESlateVisibility::Collapsed); }
	}
}

