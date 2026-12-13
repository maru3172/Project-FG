#include "ShooterFeedbackHUD.h"
#include "ShooterCharacter.h"
#include "ShooterPlayerController.h"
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
	const AShooterPlayerController* ShooterController = Cast<AShooterPlayerController>(PlayerOwner);
	if (ShooterController && ShooterController->IsWeaponTuningPanelOpen())
	{
		if (const AShooterWeapon* Weapon = ShooterController->GetWeaponBeingTuned()) { DrawWeaponTuningPanel(*Weapon); }
		return;
	}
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
	if (Weapon->GetTuningState().IsInitialized())
	{
		DrawNumber(TEXT("T  무기 조율"), IconX, IconY - 34*S, FMath::RoundToInt32(16*S), FLinearColor(.65f, .89f, .84f));
	}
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

namespace
{
	const TCHAR* TuningTraits[FShooterWeaponTuningState::ColumnCount][FShooterWeaponTuningState::CandidateCount] =
	{
		{ TEXT("반동 제어"), TEXT("정밀 조준"), TEXT("빠른 장전"), TEXT("탄창 확장"), TEXT("신속 교체") },
		{ TEXT("연속 적중"), TEXT("첫 탄 집중"), TEXT("약점 공략"), TEXT("마무리 일격"), TEXT("조준 유지") }
	};

	const TCHAR* GetTuningWeaponLabel(EShooterWeaponProfile Profile)
	{
		switch (Profile)
		{
		case EShooterWeaponProfile::Pistol: return TEXT("권총");
		case EShooterWeaponProfile::Launcher: return TEXT("유탄 발사기");
		default: return TEXT("자동소총");
		}
	}
}

void AShooterFeedbackHUD::ResetWeaponTuningControls()
{
	TuningHits.Reset();
	TuningFocus = INDEX_NONE;
	SelectedTuningColumn = INDEX_NONE;
	SelectedTuningCandidate = INDEX_NONE;
	ExclusionToReplace = INDEX_NONE;
}

void AShooterFeedbackHUD::DrawWeaponTuningPanel(const AShooterWeapon& Weapon)
{
	const FShooterWeaponTuningState& State = Weapon.GetTuningState();
	TuningHits.Reset();
	if (!NumberFont || !State.IsInitialized()) { return; }

	constexpr float Width = 852.0f;
	constexpr float Height = 568.0f;
	constexpr float ColumnWidth = 386.0f;
	const float Scale = FMath::Min3(Canvas->ClipX / 920.0f, Canvas->ClipY / 620.0f, 1.25f);
	if (Scale <= 0.0f) { return; }
	const FVector2D Origin((Canvas->ClipX - Width * Scale) * .5f, (Canvas->ClipY - Height * Scale) * .5f);
	const FLinearColor White(.91f, .95f, 1.0f);
	const FLinearColor Muted(.62f, .70f, .77f);
	const FLinearColor Accent(.46f, .94f, .80f);
	const FLinearColor Border(.16f, .23f, .29f);
	float MouseX = 0.0f, MouseY = 0.0f;
	const bool bHasPointer = PlayerOwner->GetMousePosition(MouseX, MouseY);

	auto Rect = [&](float X, float Y, float W, float H, const FLinearColor& Color)
	{
		DrawRect(Color, Origin.X + X * Scale, Origin.Y + Y * Scale, W * Scale, H * Scale);
	};
	auto Label = [&](const FString& Value, float X, float Y, int32 Size, const FLinearColor& Color, bool bBold = false)
	{
		const FVector2D Position(FMath::RoundToInt32(Origin.X + X * Scale), FMath::RoundToInt32(Origin.Y + Y * Scale));
		const FSlateFontInfo Font(NumberFont, FMath::Max(10, FMath::RoundToInt32(Size * Scale)), bBold ? TEXT("Bold") : TEXT("Regular"));
		FCanvasTextItem Item(Position, FText::FromString(Value), Font, Color);
		Canvas->DrawItem(Item);
	};
	auto Button = [&](float X, float Y, float W, float H, ETuningControl Control, int32 Column, int32 Candidate,
		bool bEnabled, bool bSelected = false)
	{
		const FBox2D Bounds(Origin + FVector2D(X, Y) * Scale, Origin + FVector2D(X + W, Y + H) * Scale);
		const bool bFocused = bEnabled && (TuningFocus == TuningHits.Num() || (bHasPointer && Bounds.IsInside({MouseX, MouseY})));
		const FLinearColor Face = bSelected ? FLinearColor(.07f, .21f, .21f) : FLinearColor(.059f, .095f, .13f);
		Rect(X, Y, W, H, bEnabled ? Face : FLinearColor(.044f, .06f, .08f));
		if (bFocused || bSelected)
		{
			Rect(X, Y, 2, H, Accent);
			Rect(X, Y + H - 1, W, 1, Accent);
		}
		TuningHits.Add({Bounds, Control, Column, Candidate, bEnabled});
	};

	DrawRect(FLinearColor(.006f, .011f, .017f, .78f), 0, 0, Canvas->ClipX, Canvas->ClipY);
	Rect(-1, -1, Width + 2, Height + 2, Border);
	Rect(0, 0, Width, Height, FLinearColor(.028f, .045f, .063f));
	Label(TEXT("무기 조율"), 28, 20, 30, White, true);
	Label(FString::Printf(TEXT("%s  ·  연습 조율 아이템 %d개"), GetTuningWeaponLabel(Weapon.GetWeaponProfile()), State.Items),
		28, 62, 17, Accent);
	Button(738, 24, 86, 34, ETuningControl::Close, INDEX_NONE, INDEX_NONE, true);
	Label(TEXT("닫기"), 761, 30, 17, White);
	Rect(28, 96, 796, 1, Border);

	for (int32 Column = 0; Column < State.Columns.Num(); ++Column)
	{
		const FShooterWeaponTuningColumn& Pool = State.Columns[Column];
		const float X = Column == 0 ? 28.0f : 438.0f;
		const bool bLocked = State.LockedColumn == Column;
		Label(FString::Printf(TEXT("%s  ·  후보 %d / %d"), Column == 0 ? TEXT("왼쪽 열") : TEXT("오른쪽 열"),
			Pool.CountCandidates(), FShooterWeaponTuningState::CandidateCount), X, 116, 19, White, true);
		Button(X + 268, 109, 118, 34, ETuningControl::Lock, Column, INDEX_NONE, true, bLocked);
		Label(bLocked ? TEXT("잠금 해제") : TEXT("속성 잠금"), X + 284, 115, 16, bLocked ? Accent : White);
		for (int32 Candidate = 0; Candidate < FShooterWeaponTuningState::CandidateCount; ++Candidate)
		{
			const float Y = 154.0f + Candidate * 46.0f;
			const bool bExcluded = Pool.IsExcluded(Candidate);
			const bool bCurrent = Pool.Trait == Candidate;
			const bool bSelected = SelectedTuningColumn == Column && (Candidate == SelectedTuningCandidate || Candidate == ExclusionToReplace);
			Button(X, Y, ColumnWidth, 40, ETuningControl::Candidate, Column, Candidate, !bLocked, bSelected);
			Label(TuningTraits[Column][Candidate], X + 13, Y + 8, 18, bExcluded ? Muted : White, bCurrent);
			if (bCurrent || bExcluded)
			{
				const TCHAR* Status = bCurrent && bExcluded ? TEXT("현재 · 제외") : bCurrent ? TEXT("현재") : TEXT("제외");
				Label(Status, X + 276, Y + 9, 16, bCurrent ? Accent : Muted);
			}
		}
	}

	const bool bReplacing = ExclusionToReplace != INDEX_NONE;
	const bool bCandidateSelected = SelectedTuningCandidate != INDEX_NONE;
	const auto Action = bReplacing ? EShooterWeaponTuningAction::ReplaceExclusion : EShooterWeaponTuningAction::ExcludeAndRoll;
	const int32 RollCost = State.GetCost(EShooterWeaponTuningAction::Roll, INDEX_NONE, INDEX_NONE, INDEX_NONE);
	const int32 SelectionCost = State.GetCost(Action, SelectedTuningColumn, SelectedTuningCandidate, ExclusionToReplace);
	const bool bCanApply = SelectionCost != INDEX_NONE && State.Items >= SelectionCost;
	const bool bCanRoll = RollCost != INDEX_NONE && State.Items >= RollCost;
	FString Selection = TEXT("제외할 후보를 선택하세요. 이미 제외한 후보는 교체할 수 있습니다.");
	if (bReplacing && bCandidateSelected)
	{
		Selection = FString::Printf(TEXT("%s 복구   →   %s 제외"), TuningTraits[SelectedTuningColumn][ExclusionToReplace],
			TuningTraits[SelectedTuningColumn][SelectedTuningCandidate]);
	}
	else if (bReplacing) { Selection = TEXT("같은 열에서 새로 제외할 후보를 선택하세요."); }
	else if (bCandidateSelected)
	{
		Selection = SelectionCost == INDEX_NONE ? TEXT("각 열에는 후보를 한 개 이상 남겨야 합니다.")
			: FString::Printf(TEXT("제외할 후보 · %s"), TuningTraits[SelectedTuningColumn][SelectedTuningCandidate]);
	}
	Label(Selection, 28, 397, 17, White);
	Button(28, 437, ColumnWidth, 44, ETuningControl::ApplySelection, INDEX_NONE, INDEX_NONE, bCanApply);
	const int32 DisplaySelectionCost = bReplacing ? FShooterWeaponTuningState::ReplaceCost : RollCost;
	Label(FString::Printf(TEXT("%s  ·  %d개"), bReplacing ? TEXT("제외 대상 교체") : TEXT("제외하고 조율"), DisplaySelectionCost),
		42, 446, 19, bCanApply ? Accent : Muted, true);
	Button(438, 437, ColumnWidth, 44, ETuningControl::Roll, INDEX_NONE, INDEX_NONE, bCanRoll);
	Label(FString::Printf(TEXT("현재 후보로 조율  ·  %d개"), RollCost), 452, 446, 19, bCanRoll ? White : Muted, true);
	Label(!bCanRoll ? TEXT("조율 아이템 부족") : TEXT("↑ ↓ 이동    Enter 선택    T 닫기"), 28, 505, 16, Muted);
}

void AShooterFeedbackHUD::SelectWeaponTuningAtCursor()
{
	float X = 0.0f, Y = 0.0f;
	if (!PlayerOwner || !PlayerOwner->GetMousePosition(X, Y)) { return; }
	for (int32 Index = 0; Index < TuningHits.Num(); ++Index)
	{
		if (!TuningHits[Index].bEnabled || !TuningHits[Index].Bounds.IsInside({X, Y})) { continue; }
		TuningFocus = Index;
		ConfirmWeaponTuningFocus();
		return;
	}
}

void AShooterFeedbackHUD::MoveWeaponTuningFocus(int32 Direction)
{
	const int32 Count = TuningHits.Num();
	if (Count == 0) { return; }
	int32 Next = TuningFocus == INDEX_NONE && Direction < 0 ? 0 : TuningFocus;
	for (int32 Step = 0; Step < Count; ++Step)
	{
		Next = (Next + Direction + Count) % Count;
		if (TuningHits[Next].bEnabled) { TuningFocus = Next; return; }
	}
}

void AShooterFeedbackHUD::ConfirmWeaponTuningFocus()
{
	if (TuningHits.IsValidIndex(TuningFocus) && TuningHits[TuningFocus].bEnabled)
	{
		ActivateTuningControl(TuningHits[TuningFocus]);
	}
}

void AShooterFeedbackHUD::ActivateTuningControl(const FTuningHit& Hit)
{
	AShooterPlayerController* PC = Cast<AShooterPlayerController>(PlayerOwner);
	const AShooterWeapon* Weapon = PC ? PC->GetWeaponBeingTuned() : nullptr;
	if (!PC || !PC->IsWeaponTuningPanelOpen() || !IsValid(Weapon)) { return; }
	const FShooterWeaponTuningState& State = Weapon->GetTuningState();
	switch (Hit.Control)
	{
	case ETuningControl::Close:
		PC->ToggleWeaponTuningPanel();
		return;
	case ETuningControl::Lock:
		PC->RequestWeaponTuning(EShooterWeaponTuningAction::ToggleLock, Hit.Column, INDEX_NONE, INDEX_NONE);
		break;
	case ETuningControl::Candidate:
		if (Hit.Column != SelectedTuningColumn) { ExclusionToReplace = INDEX_NONE; }
		SelectedTuningColumn = Hit.Column;
		if (State.Columns[Hit.Column].IsExcluded(Hit.Candidate))
		{
			ExclusionToReplace = ExclusionToReplace == Hit.Candidate ? INDEX_NONE : Hit.Candidate;
			SelectedTuningCandidate = INDEX_NONE;
		}
		else { SelectedTuningCandidate = Hit.Candidate; }
		return;
	case ETuningControl::ApplySelection:
		PC->RequestWeaponTuning(ExclusionToReplace == INDEX_NONE ? EShooterWeaponTuningAction::ExcludeAndRoll
			: EShooterWeaponTuningAction::ReplaceExclusion, SelectedTuningColumn, SelectedTuningCandidate, ExclusionToReplace);
		break;
	case ETuningControl::Roll:
		PC->RequestWeaponTuning(EShooterWeaponTuningAction::Roll, INDEX_NONE, INDEX_NONE, INDEX_NONE);
		break;
	}
	SelectedTuningColumn = INDEX_NONE;
	SelectedTuningCandidate = INDEX_NONE;
	ExclusionToReplace = INDEX_NONE;
}
