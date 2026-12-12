#include "ShooterFeedbackHUD.h"
#include "ShooterCharacter.h"
#include "ShooterWeapon.h"
#include "Engine/Canvas.h"
#include "GameFramework/PlayerController.h"
#include "CanvasItem.h"
#include "Fonts/SlateFontInfo.h"
#include "Engine/Font.h"
#include "Engine/Engine.h"
#include "Misc/App.h"
#include "ShooterNPC.h"
#include "Components/SkeletalMeshComponent.h"
#include "EngineUtils.h"
#include "Engine/World.h"
#include "World/FGWorldDirector.h"

void AShooterFeedbackHUD::DrawCharacterHealthBars()
{
	FVector Eye; FRotator Rotation;
	PlayerOwner->GetPlayerViewPoint(Eye,Rotation);
	const float Scale=FMath::Clamp(Canvas->ClipY/900.0f,.7f,1.6f);
	FCollisionQueryParams Params(SCENE_QUERY_STAT(OverheadHealthVisibility),false,PlayerOwner->GetPawn());
	const AFGWorldDirector* Director=AFGWorldDirector::Find(GetWorld());
	if (Director) { Director->IgnoreOtherPhases(Params,PlayerOwner); }
	for (TActorIterator<AShooterNPC> It(GetWorld()); It; ++It)
	{
		const AShooterNPC* NPC=*It;
		if (Director && !Director->IsVisibleTo(NPC,PlayerOwner)) { continue; }
		if (NPC->ActorHasTag(TEXT("FieldRaidBoss"))) { continue; }
		const float Width=(NPC->bIsZoneBoss ? 122.0f : 76.0f)*Scale, Height=(NPC->bIsZoneBoss ? 8.0f : 6.0f)*Scale;
		const float Alpha=NPC->GetHealthBarOpacity();
		const FVector Anchor=NPC->GetHealthBarLocation();
		if (Alpha<=0.0f || NPC->IsHidden() || FVector::DistSquared(Eye,Anchor)>FMath::Square(8000.0f) || FVector::DotProduct(Anchor-Eye,Rotation.Vector())<=0.0f) { continue; }
		FVector2D Screen;
		if (!PlayerOwner->ProjectWorldLocationToScreen(Anchor,Screen) || Screen.X<Width || Screen.X>Canvas->ClipX-Width || Screen.Y<12 || Screen.Y>Canvas->ClipY-12) { continue; }
		// Trace to the head, not the elevated bar, so a wall hides the label.
		const FVector Head=NPC->GetMesh()->DoesSocketExist(TEXT("head")) ? NPC->GetMesh()->GetSocketLocation(TEXT("head")) : Anchor-FVector(0,0,28);
		FHitResult Hit;
		GetWorld()->LineTraceSingleByChannel(Hit,Eye,Head,ECC_Visibility,Params);
		if (Hit.bBlockingHit && Hit.GetActor()!=NPC) { continue; }
		const float X=FMath::RoundToFloat(Screen.X-Width*.5f), Y=FMath::RoundToFloat(Screen.Y);
		const float Current=NPC->GetHealthFraction(), Tail=NPC->GetDamageTrailFraction();
		const FLinearColor HealthColor=NPC->bIsZoneBoss ? FLinearColor(.95f,.58f,.17f,.98f) : FLinearColor(.8f,.12f,.15f,.98f);
		DrawRect(FLinearColor(.01f,.015f,.02f,.8f*Alpha),X-2*Scale,Y-2*Scale,Width+4*Scale,Height+4*Scale);
		DrawRect(FLinearColor(.075f,.035f,.04f,.9f*Alpha),X,Y,Width,Height);
		if (Tail>Current)
		{
			const FLinearColor TrailColor=FMath::Lerp(HealthColor,NPC->bIsZoneBoss ? FLinearColor(1,.86f,.58f,.65f) : FLinearColor(1.0f,.62f,.59f,.65f),NPC->GetDamageTrailTint());
			DrawRect(FLinearColor(TrailColor.R,TrailColor.G,TrailColor.B,TrailColor.A*Alpha),X+Width*Current,Y,Width*(Tail-Current),Height);
		}
		DrawRect(FLinearColor(HealthColor.R,HealthColor.G,HealthColor.B,HealthColor.A*Alpha),X,Y,Width*Current,Height);
		if (NPC->bIsZoneBoss)
		{
			FCanvasTextItem Name(FVector2D(X,Y-21*Scale),NPC->BossName,FSlateFontInfo(NumberFont,FMath::RoundToInt(14*Scale),TEXT("Regular")),FLinearColor(1,.78f,.43f,Alpha));
			Name.EnableShadow(FLinearColor(0,0,0,.8f*Alpha));
			Canvas->DrawItem(Name);
		}
	}
}

AShooterFeedbackHUD::AShooterFeedbackHUD()
{
}

void AShooterFeedbackHUD::BeginPlay()
{
	Super::BeginPlay();
	if (!NumberFont && GEngine && !IsRunningDedicatedServer() && FApp::CanEverRender())
	{
		NumberFont=UEngine::GetMediumFont();
		ensureMsgf(IsValid(NumberFont),TEXT("Engine font unavailable when the shooter HUD begins play."));
	}
}

void AShooterFeedbackHUD::DrawHUD()
{
	Super::DrawHUD();
	AShooterCharacter* Character = PlayerOwner ? Cast<AShooterCharacter>(PlayerOwner->GetPawn()) : nullptr;
	if (!Canvas || !Character || Character->IsDead()) { return; }
	DrawCharacterHealthBars();
	if (Character->IsHoverBikeMounted()) { return; }
	AShooterWeapon* Weapon = Character->GetCurrentWeapon();
	if (!Weapon) { return; }
	const float S = Canvas->ClipY / 900.0f;
	const float IconX = 36.0f * S;
	const float IconY = Canvas->ClipY - 89.0f * S;
	// Rasterize at the final pixel size instead of enlarging the small canvas
	// debug font. Integer positions keep the glyph edges on the pixel grid.
	auto DrawNumber = [this](const FString& Value, float Left, float Top, int32 Size, const FLinearColor& Color)
	{
		const FSlateFontInfo FontInfo(NumberFont,FMath::Max(10,Size),TEXT("Bold"));
		FCanvasTextItem Item(FVector2D(FMath::RoundToInt(Left),FMath::RoundToInt(Top)),FText::FromString(Value),FontInfo,Color);
		Canvas->DrawItem(Item);
	};
	DrawRect(FLinearColor(0.008f,0.014f,0.019f,0.38f),IconX-10*S,IconY-7*S,278*S,66*S);
	TArray<FVector2D> Outline;
	switch (Weapon->GetWeaponProfile())
	{
	case EShooterWeaponProfile::Pistol:
		Outline = {{9,5},{91,5},{94,10},{94,18},{72,18},{64,25},{53,25},{45,48},{27,48},{33,22},{9,22},{9,5}};
		break;
	case EShooterWeaponProfile::Launcher:
		Outline = {{0,12},{15,12},{21,5},{85,5},{92,10},{110,10},{110,26},{90,26},{82,32},{60,32},{56,46},{44,46},{45,31},{25,31},{16,42},{2,42},{6,26},{0,26},{0,12}};
		break;
	default:
		Outline = {{0,14},{14,14},{17,7},{31,7},{34,11},{71,11},{74,16},{110,16},{110,22},{76,22},{68,28},{50,28},{47,46},{34,46},{36,28},{26,28},{18,40},{5,40},{9,26},{0,25},{0,14}};
		break;
	}
	const FLinearColor IconColor(0.94f,0.97f,1.0f,0.95f);
	for (int32 I=1; I<Outline.Num(); ++I)
	{
		DrawLine(IconX+Outline[I-1].X*S,IconY+Outline[I-1].Y*S,IconX+Outline[I].X*S,IconY+Outline[I].Y*S,IconColor,1.7f*S);
	}
	if (Weapon->GetWeaponProfile() == EShooterWeaponProfile::Rifle)
	{
		DrawLine(IconX+40*S,IconY+11*S,IconX+40*S,IconY+2*S,IconColor,1.4f*S);
		DrawLine(IconX+40*S,IconY+2*S,IconX+54*S,IconY+2*S,IconColor,1.4f*S);
		DrawLine(IconX+54*S,IconY+2*S,IconX+54*S,IconY+11*S,IconColor,1.4f*S);
	}
	DrawNumber(FString::FromInt(Weapon->GetBulletCount()),IconX+139*S,IconY+0*S,FMath::RoundToInt(42*S),FLinearColor::White);
	DrawNumber(FString::Printf(TEXT("/ %d"),Weapon->GetMagazineSize()),IconX+211*S,IconY+21*S,FMath::RoundToInt(20*S),FLinearColor(0.72f,0.78f,0.8f));
	const float X = Canvas->ClipX * 0.5f;
	const float Y = Canvas->ClipY * 0.5f;
	const float Gap = (4.0f + Character->GetShotBloom()) * S;
	FLinearColor White(0.87f, 0.97f, 1.0f, 0.85f * (1.0f - Character->GetAimBlend() * 0.6f));
	if (!Weapon->IsReloading())
	{
		for (int32 I = 0; I < 4; ++I)
		{
			const FVector2D D(FMath::Cos(I * HALF_PI), FMath::Sin(I * HALF_PI));
			DrawLine(X + D.X * Gap, Y + D.Y * Gap, X + D.X * (Gap + 5.0f * S), Y + D.Y * (Gap + 5.0f * S), FLinearColor(0.01f,0.02f,0.03f,0.8f), 3.5f * S);
			DrawLine(X + D.X * Gap, Y + D.Y * Gap, X + D.X * (Gap + 5.0f * S), Y + D.Y * (Gap + 5.0f * S), White, 1.5f * S);
		}
		DrawRect(White, X - S, Y - S, 2.0f*S, 2.0f*S);
	}
	if (Character->GetHitFeedbackRemaining() > 0.0f)
	{
		const bool bKill = Character->WasLastHitKill();
		const bool bHead = Character->WasLastHitHeadshot();
		const float Alpha = FMath::Min(1.0f, Character->GetHitFeedbackRemaining() * 12.0f);
		const FLinearColor Color = bHead ? FLinearColor(1.0f,0.72f,0.17f,Alpha) : bKill ? FLinearColor(1.0f,0.4f,0.13f,Alpha) : FLinearColor(0.52f,1.0f,0.88f,Alpha);
		const float Inner = (bKill ? 8.0f : 6.0f) * S;
		const float Outer = (bKill ? 17.0f : 12.0f) * S;
		for (int32 I=0; I<4; ++I)
		{
			const float A = PI * 0.25f + I * HALF_PI;
			const FVector2D D(FMath::Cos(A),FMath::Sin(A));
			DrawLine(X+D.X*Inner,Y+D.Y*Inner,X+D.X*Outer,Y+D.Y*Outer,Color,(bKill ? 2.4f : 1.8f)*S);
		}
		DrawNumber(FString::Printf(TEXT("%.0f"),Character->GetLastConfirmedDamage()),X+22*S,Y-30*S,FMath::RoundToInt(18*S),Color);
		if (bHead)
		{
			const float Radius = (bKill ? 17.0f : 14.0f)*S;
			DrawLine(X,Y-Radius,X+Radius,Y,Color,1.4f*S);
			DrawLine(X+Radius,Y,X,Y+Radius,Color,1.4f*S);
			DrawLine(X,Y+Radius,X-Radius,Y,Color,1.4f*S);
			DrawLine(X-Radius,Y,X,Y-Radius,Color,1.4f*S);
			DrawNumber(TEXT("HEADSHOT"),X+22*S,Y-7*S,FMath::RoundToInt(12*S),Color);
		}
	}
	if (Weapon->IsReloading())
	{
		const float Width = 66.0f*S;
		DrawRect(FLinearColor(0.015f,0.025f,0.03f,0.65f),X-Width*0.5f,Y+30*S,Width,3*S);
		DrawRect(FLinearColor(0.46f,0.95f,0.82f,0.9f),X-Width*0.5f,Y+30*S,Width*Weapon->GetReloadProgress(),3*S);
	}
}
