#include "World/FGWorldHUD.h"
#include "World/FGWorldDirector.h"
#include "World/FGFieldRaidSite.h"
#include "World/FGFieldRaidBoss.h"
#include "EngineUtils.h"
#include "ShooterCharacter.h"
#include "ShooterNPC.h"
#include "ShooterPlayerController.h"
#include "Engine/Canvas.h"
#include "Engine/Font.h"
#include "Engine/Texture2D.h"
#include "CanvasItem.h"
#include "Fonts/SlateFontInfo.h"
#include "UObject/ConstructorHelpers.h"

namespace
{
	bool ContainsMapPoint(const TArray<FVector2D>& Polygon,FVector2D P)
	{
		bool Inside=false;
		for (int32 I=0,J=Polygon.Num()-1; I<Polygon.Num(); J=I++)
		{
			const auto& A=Polygon[I]; const auto& B=Polygon[J];
			if ((A.Y>P.Y)!=(B.Y>P.Y) && P.X<(B.X-A.X)*(P.Y-A.Y)/(B.Y-A.Y)+A.X) { Inside=!Inside; }
		}
		return Inside;
	}
}

AFGWorldHUD::AFGWorldHUD()
{
	static ConstructorHelpers::FObjectFinder<UFont> Font(TEXT("/Engine/EngineFonts/Roboto.Roboto"));
	MapFont=Font.Object;
	static ConstructorHelpers::FObjectFinder<UTexture2D> Continent(TEXT("/Game/World/Prototype/Maps/T_WorldContinent.T_WorldContinent"));
	ContinentTexture=Continent.Object;
}

void AFGWorldHUD::Text(const FString& Value,FVector2D Position,int32 Size,FLinearColor Color)
{
	FCanvasTextItem Item(FVector2D(FMath::RoundToInt(Position.X),FMath::RoundToInt(Position.Y)),FText::FromString(Value),FSlateFontInfo(MapFont,Size,TEXT("Regular")),Color);
	Item.EnableShadow(FLinearColor(0,0,0,.7f));
	Canvas->DrawItem(Item);
}

void AFGWorldHUD::DrawHUD()
{
	MapHits.Reset();
	AShooterPlayerController* PC=Cast<AShooterPlayerController>(PlayerOwner);
	AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (!Canvas || !PC || !D) { Super::DrawHUD(); return; }
	if (PC->IsWorldMapOpen()) { DrawWorldMap(D,PC); return; }
	Super::DrawHUD();
	DrawLocalMinimap(D,PC);
	const float S=Canvas->ClipY/900.0f;
	if (PC->GetPawn())
	{
		for (TActorIterator<AFGFieldRaidSite> It(GetWorld());It;++It)
		{
			const AFGFieldRaidSite* Site=*It;
			if (FVector::DistSquared2D(PC->GetPawn()->GetActorLocation(),Site->GetActorLocation())>FMath::Square(Site->ArenaRadius+2800)) { continue; }
			const float Available=MinimapLeft>0 ? MinimapLeft-20*S : Canvas->ClipX;
			const float Width=FMath::Min(680*S,Available*.82f),X=(Available-Width)*.5f,Y=160*S;
			Text(Site->ArenaName.ToString()+TEXT(" · 필드 레이드"),{X,Y-50*S},FMath::RoundToInt(13*S),FLinearColor(.85f,.76f,.56f));
			if (Site->GetServerTime()-Site->LastClearServerTime<7)
			{
				const FString Kind=Site->LastClearKind==2 ? TEXT("무피격 단독 토벌") : Site->LastClearKind==1 ? TEXT("단독 토벌") : TEXT("협동 토벌");
				Text(Kind+FString::Printf(TEXT(" · %.1f초"),Site->LastClearSeconds),{X,Y},FMath::RoundToInt(25*S),FLinearColor(1,.83f,.4f));return;
			}
			const AFGFieldRaidBoss* Boss=Site->ActiveBoss;
			if (!IsValid(Boss) || Boss->CurrentHP<=0)
			{
				Text(FString::Printf(TEXT("다시 나타나기까지 %d초"),FMath::Max(0,FMath::CeilToInt(Site->NextSpawnServerTime-Site->GetServerTime()))),{X,Y},FMath::RoundToInt(17*S),FLinearColor(.75f,.8f,.85f));return;
			}
			Text(Site->RaidName.ToString(),{X,Y-28*S},FMath::RoundToInt(21*S),FLinearColor(1,.83f,.5f));
			DrawRect(FLinearColor(.01f,.015f,.025f,.86f),X-4*S,Y-4*S,Width+8*S,22*S);
			DrawRect(FLinearColor(.32f,.24f,.15f),X,Y,Width,13*S);
			DrawRect(FLinearColor(1,.84f,.51f,.65f),X,Y,Width*Boss->GetDamageTrailFraction(),13*S);
			DrawRect(Boss->IsEnraged() ? FLinearColor(.95f,.3f,.14f) : FLinearColor(.88f,.6f,.22f),X,Y,Width*Boss->GetHealthFraction(),13*S);
			Text(FString::Printf(TEXT("권장 3명 이상 · 현재 %d명%s"),Site->ParticipantCount,Boss->IsEnraged() ? TEXT(" · 격노") : TEXT(" · 솔로 도전 가능")),{X,Y+30*S},FMath::RoundToInt(12*S),FLinearColor(.8f,.85f,.87f));
			Text(Boss->GetAttackCue().ToString(),{X,Y+54*S},FMath::RoundToInt(17*S),FLinearColor(1,.8f,.45f));
			return;
		}
	}
	for (const auto& Event : D->PublicEvents)
	{
		if (D->Zones.IsValidIndex(Event.ZoneIndex) && D->IsEventActive(Event.ZoneIndex))
		{
			const float Y=(115+Event.RegionIndex*27)*S;
			Text(FString::Printf(TEXT("공개 이벤트 · %s  %d초"),*D->Zones[Event.ZoneIndex].Name.ToString(),FMath::CeilToInt(Event.EndTime-D->GetWorldTime())),{44*S,Y},FMath::RoundToInt(14*S),FLinearColor(1,.77f,.32f));
		}
	}
}

void AFGWorldHUD::DrawLocalMinimap(AFGWorldDirector* D,AShooterPlayerController* PC)
{
	MinimapLeft=0;
	if (!PC->GetPawn() || !D->Regions.IsValidIndex(D->ActiveRegionIndex)) { return; }
	const auto& Region=D->Regions[D->ActiveRegionIndex];
	const float S=Canvas->ClipY/900.0f,Size=FMath::Clamp(200*S,160.0f,270.0f),Margin=FMath::Max(12.0f,20*S);
	const float X=Canvas->ClipX-Size-Margin,Y=Margin,Range=10000;
	MinimapLeft=X;
	const FVector Center=PC->GetPawn()->GetActorLocation();
	const FVector2D Span=Region.Maximum-Region.Minimum;
	DrawRect(FLinearColor(.006f,.014f,.02f,.94f),X-4,Y-4,Size+8,Size+61);
	if (Region.MapTexture && Span.X>0 && Span.Y>0)
	{
		const float U=(Center.X-Range-Region.Minimum.X)/Span.X,V=(Region.Maximum.Y-Center.Y-Range)/Span.Y;
		const float UW=Range*2/Span.X,VH=Range*2/Span.Y;
		const float A=FMath::Max(0.0f,U),B=FMath::Max(0.0f,V),C=FMath::Min(1.0f,U+UW),E=FMath::Min(1.0f,V+VH);
		if (C>A && E>B) { DrawTexture(Region.MapTexture,X+(A-U)/UW*Size,Y+(B-V)/VH*Size,(C-A)/UW*Size,(E-B)/VH*Size,A,B,C-A,E-B,FLinearColor::White,BLEND_Translucent); }
	}
	const FLinearColor Frame(.6f,.72f,.75f,.8f),Enemy(.98f,.22f,.2f),BossColor(1,.73f,.24f),Friend(.3f,.95f,.92f);
	DrawLine(X,Y,X+Size,Y,Frame,1);DrawLine(X+Size,Y,X+Size,Y+Size,Frame,1);
	DrawLine(X+Size,Y+Size,X,Y+Size,Frame,1);DrawLine(X,Y+Size,X,Y,Frame,1);
	auto Project=[&](FVector P){return FVector2D(X+Size*.5f+(P.X-Center.X)/Range*Size*.5f,Y+Size*.5f-(P.Y-Center.Y)/Range*Size*.5f);};
	auto Visible=[&](FVector2D P){return P.X>X+5 && P.Y>Y+5 && P.X<X+Size-5 && P.Y<Y+Size-5;};
	for (TActorIterator<AShooterNPC> It(GetWorld());It;++It)
	{
		if (It->CurrentHP<=0 || It->IsHidden()) { continue; }
		const FVector2D P=Project(It->GetActorLocation());if (!Visible(P)) { continue; }
		const FLinearColor C=It->ActorHasTag(TEXT("FieldRaidBoss")) ? FLinearColor(.85f,.4f,1) : It->bIsZoneBoss ? BossColor : Enemy;
		if (It->bIsZoneBoss || It->ActorHasTag(TEXT("FieldRaidBoss")))
		{
			const float A=5;
			DrawLine(P.X-A,P.Y,P.X,P.Y-A,C,2);DrawLine(P.X,P.Y-A,P.X+A,P.Y,C,2);
			DrawLine(P.X+A,P.Y,P.X,P.Y+A,C,2);DrawLine(P.X,P.Y+A,P.X-A,P.Y,C,2);
		}
		else { DrawRect(FLinearColor(.02f,.01f,.01f),P.X-3,P.Y-3,6,6);DrawRect(C,P.X-2,P.Y-2,4,4); }
	}
	for (TActorIterator<AShooterCharacter> It(GetWorld());It;++It)
	{
		if (*It==PC->GetPawn() || It->IsDead()) { continue; }
		const FVector2D P=Project(It->GetActorLocation());if (Visible(P)) { DrawRect(Friend,P.X-2.5f,P.Y-2.5f,5,5); }
	}
	const FVector2D P=Project(Center);
	const FVector Forward=FRotator(0,PC->GetControlRotation().Yaw,0).Vector();
	const FVector2D F(Forward.X,-Forward.Y),Side(-F.Y,F.X);
	const FVector2D Tip=P+F*8,A=P-F*5+Side*5,B=P-F*5-Side*5;
	DrawLine(Tip.X,Tip.Y,A.X,A.Y,FLinearColor::White,2);DrawLine(A.X,A.Y,B.X,B.Y,FLinearColor::White,2);DrawLine(B.X,B.Y,Tip.X,Tip.Y,FLinearColor::White,2);
	Text(TEXT("N"),{X+Size*.5f-4,Y+4},12,FLinearColor::White);
	const int32 Zone=D->GetPlayerZone(PC);
	Text(D->Zones.IsValidIndex(Zone) ? D->Zones[Zone].Name.ToString() : Region.Name.ToString(),{X+5,Y+Size+5},FMath::Max(11,FMath::RoundToInt(13*S)),FLinearColor::White);
	Text(TEXT("적 · 보스 ◆ · 동료"),{X+5,Y+Size+23},11,FLinearColor(.77f,.84f,.86f));
	Text(FString::Printf(TEXT("100 m · 위상 %02d · M 지도"),D->GetPlayerPhase(PC)+1),{X+5,Y+Size+40},10,FLinearColor(.6f,.72f,.77f));
}

void AFGWorldHUD::DrawWorldMap(AFGWorldDirector* D,AShooterPlayerController* PC)
{
	const float S=Canvas->ClipY/900.0f;
	const float W=Canvas->ClipX,H=Canvas->ClipY;
	const float Left=0,Top=0,Width=W,Height=H,Padding=32*S;
	const FLinearColor White(.9f,.95f,.97f),Muted(.52f,.65f,.7f),Gold(1,.76f,.3f);
	DrawRect(FLinearColor(.008f,.017f,.025f,1),0,0,W,H);
	const int32 R=PC->GetMapRegion();
	auto DrawOverlay=[&]()
	{
		if (!D->Regions.IsValidIndex(R))
		{
			Text(TEXT("지역 탐색"),{55*S,32*S},FMath::RoundToInt(13*S),Muted);
			Text(TEXT("전체 지역"),{55*S,57*S},FMath::RoundToInt(34*S),White);
			Text(TEXT("M 닫기    S 전체 지도    W 현재 지역    Q / E 인접 지역 열람"),{55*S,H-60*S},FMath::RoundToInt(16*S),Muted);
			return;
		}
		for (int32 I=0; I<32; ++I)
		{
			const float A=I/32.0f,B=(I+1)/32.0f;
			const FLinearColor Shade(.008f,.017f,.025f,.7f*(1-FMath::SmoothStep(0.0f,1.0f,(A+B)*.5f)));
			DrawRect(Shade,0,A*110*S,W,(B-A)*110*S);
			DrawRect(Shade,0,H-B*92*S,W,(B-A)*92*S);
		}
		Text(TEXT("지역 탐색"),{Padding,22*S},FMath::RoundToInt(13*S),Muted);
		Text(D->Regions.IsValidIndex(R) ? D->Regions[R].Name.ToString() : TEXT("전체 지역"),{Padding,47*S},FMath::RoundToInt(34*S),White);
		Text(TEXT("M 닫기    S 전체 지도    W 현재 지역    Q / E 인접 지역 열람"),{Padding,H-46*S},FMath::RoundToInt(16*S),Muted);
		Text(TEXT("휠 확대·축소    우클릭 드래그 이동    F 보기 초기화"),{Padding,H-22*S},FMath::RoundToInt(13*S),Muted);
	};
	if (!D->Regions.IsValidIndex(R))
	{
		const float AtlasLeft=55*S,AtlasTop=130*S,AtlasWidth=W-110*S,AtlasHeight=H-230*S;
		const float MapScale=FMath::Min(AtlasWidth/1200,AtlasHeight/760);
		const FVector2D MapSize(1200*MapScale,760*MapScale),MapOrigin(AtlasLeft+(AtlasWidth-MapSize.X)*.5f,AtlasTop+(AtlasHeight-MapSize.Y)*.5f);
		if (ContinentTexture) { DrawTexture(ContinentTexture,MapOrigin.X,MapOrigin.Y,MapSize.X,MapSize.Y,0,0,1,1,FLinearColor::White,BLEND_Translucent); }
		const FVector2D Centers[]={{.28f,.52f},{.55f,.24f},{.81f,.73f}};
		const FVector2D Captions[]={{.02f,.70f},{.73f,.12f},{.76f,.45f}};
		Text(TEXT("북부 산맥"),MapOrigin+MapSize*FVector2D(.31f,.12f),FMath::RoundToInt(12*S),Muted);
		Text(TEXT("남부 해역"),MapOrigin+MapSize*FVector2D(.46f,.91f),FMath::RoundToInt(12*S),Muted);
		float MX=0,MY=0; PC->GetMousePosition(MX,MY);
		for (int32 I=0; I<FMath::Min(D->Regions.Num(),3); ++I)
		{
			const auto& Region=D->Regions[I];
			const FVector2D Span=Region.Maximum-Region.Minimum;
			const float Fit=FMath::Min(MapSize.X*.20f/Span.X,MapSize.Y*.25f/Span.Y);
			const FVector2D Thumb=Span*Fit,Center=MapOrigin+MapSize*Centers[I];
			const FVector2D Start=Center-Thumb*.5f;
			const FVector2D Caption=MapOrigin+MapSize*Captions[I];
			const FBox2D TerrainHit(Start-FVector2D(12*S),Start+Thumb+FVector2D(12*S));
			const FBox2D CaptionHit(Caption-FVector2D(8*S),Caption+FVector2D(220*S,90*S));
			const bool Hover=TerrainHit.IsInside({MX,MY}) || CaptionHit.IsInside({MX,MY});
			const FLinearColor Accent=Hover ? Gold : White;
			for (int32 J=0;J<48;++J)
			{
				const float A=J*2*PI/48,B=(J+1)*2*PI/48,Radius=(Hover ? 24 : 20)*S;
				DrawLine(Center.X+FMath::Cos(A)*Radius,Center.Y+FMath::Sin(A)*Radius,Center.X+FMath::Cos(B)*Radius,Center.Y+FMath::Sin(B)*Radius,Accent,1.4f*S);
			}
			DrawLine(Center.X-7*S,Center.Y,Center.X,Center.Y-9*S,Accent,1.5f*S);
			DrawLine(Center.X,Center.Y-9*S,Center.X+7*S,Center.Y,Accent,1.5f*S);
			DrawLine(Center.X+7*S,Center.Y,Center.X,Center.Y+9*S,Accent,1.5f*S);
			DrawLine(Center.X,Center.Y+9*S,Center.X-7*S,Center.Y,Accent,1.5f*S);
			const FVector2D Leader=Caption+FVector2D(0,-8*S);
			DrawLine(Center.X,Center.Y,Leader.X,Leader.Y,FLinearColor(.68f,.79f,.8f,.65f),S);
			Text(Region.Name.ToString(),Caption,FMath::RoundToInt(24*S),Accent);
			Text(Region.Description.ToString(),Caption+FVector2D(0,38*S),FMath::RoundToInt(14*S),Muted);
			Text(Hover ? TEXT("클릭하여 지역 지도 열기") : TEXT("순찰 구역 4 · 레이드 구역 1"),Caption+FVector2D(0,65*S),FMath::RoundToInt(12*S),Hover ? Gold : Muted);
			MapHits.Add({TerrainHit,I,true});
			MapHits.Add({CaptionHit,I,true});
		}
		DrawOverlay(); return;
	}
	const auto& Region=D->Regions[R];
	// Regional cartography fills the screen at zoom 1 without cropping. The
	// independent X/Y projection is shared by terrain, markers and hit testing.
	const FVector2D Span=Region.Maximum-Region.Minimum;
	const FVector2D Scale=FVector2D(Width/Span.X,Height/Span.Y)*PC->GetMapZoom();
	const FVector2D Size=Span*Scale,Origin=FVector2D(Left+(Width-Size.X)*.5f,Top+(Height-Size.Y)*.5f)+PC->GetMapPan()*FVector2D(Width,Height);
	auto Project=[&](FVector2D P){return Origin+FVector2D((P.X-Region.Minimum.X)*Scale.X,(Region.Maximum.Y-P.Y)*Scale.Y);};
	auto Visible=[&](FVector2D P,float Margin=0){return P.X>=Left+Margin && P.X<=Left+Width-Margin && P.Y>=Top+Margin && P.Y<=Top+Height-Margin;};
	auto MarkerVisible=[&](FVector2D P,float Margin){return Visible(P,Margin) && !(P.X<320*S && P.Y<105*S) && P.Y<H-112*S;};
	float MouseX=0,MouseY=0;
	const bool HasMouse=PC->GetMousePosition(MouseX,MouseY);
	const FVector2D MouseWorld(Region.Minimum.X+(MouseX-Origin.X)/Scale.X,Region.Maximum.Y-(MouseY-Origin.Y)/Scale.Y);
	if (Region.MapTexture)
	{
		const float X=FMath::Max(float(Origin.X),Left),Y=FMath::Max(float(Origin.Y),Top);
		const float Right=FMath::Min(float(Origin.X+Size.X),Left+Width),Bottom=FMath::Min(float(Origin.Y+Size.Y),Top+Height);
		if (Right>X && Bottom>Y) { DrawTexture(Region.MapTexture,X,Y,Right-X,Bottom-Y,(X-Origin.X)/Size.X,(Y-Origin.Y)/Size.Y,(Right-X)/Size.X,(Bottom-Y)/Size.Y,FLinearColor::White,BLEND_Translucent); }
	}
	for (int32 I=0; I<D->Zones.Num(); ++I)
	{
		const auto& Z=D->Zones[I];
		if (Z.RegionIndex!=R || Z.bDedicatedRaidZone) { continue; }
		const bool ZoneHover=HasMouse && ContainsMapPoint(Z.Boundary,MouseWorld) && !ContainsMapPoint(Z.ExcludedBoundary,MouseWorld);
		const FVector2D L=Project(Z.LabelLocation);
		if (Visible(L,35*S))
		{
			const FVector2D Label(FMath::Clamp(L.X,double(Padding),double(W-190*S)),FMath::Clamp(L.Y,double(110*S),double(H-175*S)));
			Text(Z.Name.ToString(),Label,FMath::Max(14,FMath::RoundToInt(17*S)),ZoneHover ? Gold : White);
			Text(FString::Printf(TEXT("%.2f km² · %s"),Z.AreaSquareMeters/1000000,*Z.TerrainDescription.ToString()),Label+FVector2D(0,29*S),FMath::Max(11,FMath::RoundToInt(12*S)),Muted);
		}
		const FVector2D P=Project(FVector2D(Z.SpawnLocation));
		float MX=0,MY=0; PC->GetMousePosition(MX,MY);
		const bool Hover=FVector2D::Distance({MX,MY},P)<22*S;
		if (MarkerVisible(P,22*S))
		{
		for (int32 J=0;J<24;++J)
		{
			const float A=J*2*PI/24,B=(J+1)*2*PI/24;
			DrawLine(P.X+FMath::Cos(A)*10*S,P.Y+FMath::Sin(A)*10*S,P.X+FMath::Cos(B)*10*S,P.Y+FMath::Sin(B)*10*S,Hover ? Gold : White,1.6f*S);
		}
		DrawLine(P.X-4*S,P.Y-2*S,P.X,P.Y+4*S,Hover ? Gold : White,1.8f*S);
		DrawLine(P.X,P.Y+4*S,P.X+4*S,P.Y-2*S,Hover ? Gold : White,1.8f*S);
		Text(Hover ? TEXT("스폰 지점 · 클릭하여 이동") : TEXT("스폰"),P+FVector2D(15*S,-6*S),FMath::RoundToInt(11*S),Hover ? Gold : White);
		MapHits.Add({FBox2D(P-FVector2D(22*S),P+FVector2D(22*S)),I,false});
		}
		if (!Z.BossName.IsEmpty())
		{
			const FVector2D B=Project(FVector2D(Z.BossLocation));
			if (MarkerVisible(B,24*S))
			{
			const FLinearColor BossColor(1,.55f,.25f);
			DrawLine(B.X-7*S,B.Y-7*S,B.X+7*S,B.Y+7*S,BossColor,2*S);
			DrawLine(B.X-7*S,B.Y+7*S,B.X+7*S,B.Y-7*S,BossColor,2*S);
			Text(Z.BossName.ToString(),B+FVector2D(13*S,-8*S),FMath::RoundToInt(11*S),BossColor);
			}
		}
		if (D->IsEventActive(I) && MarkerVisible(Project(FVector2D(Z.EventLocation)),24*S))
		{
			const FVector2D E=Project(FVector2D(Z.EventLocation));
			const float Radius=(13+3*FMath::Sin(D->GetWorldTime()*3))*S;
			DrawLine(E.X-Radius,E.Y,E.X,E.Y-Radius,Gold,2*S); DrawLine(E.X,E.Y-Radius,E.X+Radius,E.Y,Gold,2*S);
			DrawLine(E.X+Radius,E.Y,E.X,E.Y+Radius,Gold,2*S); DrawLine(E.X,E.Y+Radius,E.X-Radius,E.Y,Gold,2*S);
			Text(TEXT("공개 이벤트"),E+FVector2D(20*S,-8*S),FMath::RoundToInt(14*S),Gold);
		}
	}
	if (!Region.RaidName.IsEmpty())
	{
		const FVector2D P=Project(FVector2D(Region.RaidLocation));
		if (MarkerVisible(P,25*S))
		{
			const FLinearColor RaidColor(1,.77f,.28f);const float A=12*S;
			DrawLine(P.X-A,P.Y,P.X,P.Y-A,RaidColor,3*S);DrawLine(P.X,P.Y-A,P.X+A,P.Y,RaidColor,3*S);
			DrawLine(P.X+A,P.Y,P.X,P.Y+A,RaidColor,3*S);DrawLine(P.X,P.Y+A,P.X-A,P.Y,RaidColor,3*S);
			DrawRect(RaidColor,P.X-3*S,P.Y-3*S,6*S,6*S);
			Text(Region.RaidArenaName.ToString(),P+FVector2D(18*S,-15*S),FMath::RoundToInt(14*S),RaidColor);
			Text(TEXT("필드 레이드 · 권장 3명 이상 · 도보 접근"),P+FVector2D(18*S,9*S),FMath::RoundToInt(11*S),FLinearColor(.93f,.86f,.69f));
		}
	}
	const int32 Current=D->GetPlayerZone(PC);
	if (PC->GetPawn() && D->Zones.IsValidIndex(Current) && D->Zones[Current].RegionIndex==R)
	{
		const FVector2D P=Project(FVector2D(PC->GetPawn()->GetActorLocation()));
		if (Visible(P,12*S))
		{
		DrawRect(FLinearColor(.3f,1,.85f),P.X-3*S,P.Y-3*S,6*S,6*S);
		Text(TEXT("현재 위치"),P+FVector2D(-55*S,-30*S),FMath::RoundToInt(12*S),FLinearColor(.3f,1,.85f));
		}
	}
	// Feather only the cropped viewport rim. No blur is applied to the terrain:
	// its sharp interior remains readable while all four outer edges meet the UI.
	const float Feather=FMath::Min(Width,Height)*.10f;
	for (int32 I=0; I<64; ++I)
	{
		const float A=I/64.0f,B=(I+1)/64.0f;
		const float Alpha=1.0f-FMath::SmoothStep(0.0f,1.0f,(A+B)*.5f);
		const FLinearColor Background(.008f,.017f,.025f,Alpha);
		DrawRect(Background,Left+A*Feather,Top,(B-A)*Feather,Height);
		DrawRect(Background,Left+Width-B*Feather,Top,(B-A)*Feather,Height);
		DrawRect(Background,Left,Top+A*Feather,Width,(B-A)*Feather);
		DrawRect(Background,Left,Top+Height-B*Feather,Width,(B-A)*Feather);
	}
	Text(TEXT("N ↑"),{W-64*S,Padding},FMath::RoundToInt(16*S),White);
	const float Bar=20000*Scale.X;
	DrawLine(Padding,H-92*S,Padding+Bar,H-92*S,White,2*S);
	Text(TEXT("200 m"),{Padding,H-87*S},FMath::RoundToInt(12*S),Muted);
	DrawOverlay();
}

void AFGWorldHUD::SelectAtCursor()
{
	AShooterPlayerController* PC=Cast<AShooterPlayerController>(PlayerOwner);
	float X=0,Y=0;
	if (!PC || !PC->IsWorldMapOpen() || !PC->GetMousePosition(X,Y)) { return; }
	for (const auto& Hit : MapHits)
	{
		if (Hit.Bounds.IsInside({X,Y}))
		{
			if (Hit.bRegion) { PC->SelectMapRegion(Hit.Index); }
			else { PC->RequestWorldTravel(Hit.Index); }
			return;
		}
	}
}
