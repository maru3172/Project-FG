#include "World/FGWorldHUD.h"
#include "World/FGWorldDirector.h"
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
	const int32 Z=D->GetPlayerZone(PC);
	const float S=Canvas->ClipY/900.0f;
	if (D->Zones.IsValidIndex(Z))
	{
		const auto& Zone=D->Zones[Z];
		const float BannerX=Canvas->ClipX-428*S;
		DrawRect(FLinearColor(.008f,.018f,.026f,.65f),BannerX,24*S,400*S,72*S);
		Text(Zone.Name.ToString(),{BannerX+16*S,31*S},FMath::RoundToInt(22*S),FLinearColor::White);
		Text(FString::Printf(TEXT("위상 %02d  ·  %d / %d        M 지도"),D->GetPlayerPhase(PC)+1,D->GetPhasePopulation(Z,D->GetPlayerPhase(PC)),D->MaxPlayersPerPhase),{BannerX+16*S,63*S},FMath::RoundToInt(13*S),FLinearColor(.64f,.76f,.8f));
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
			Text(Hover ? TEXT("클릭하여 지역 지도 열기") : TEXT("순찰 지역  ·  구역 4"),Caption+FVector2D(0,65*S),FMath::RoundToInt(12*S),Hover ? Gold : Muted);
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
		if (Z.RegionIndex!=R) { continue; }
		const bool ZoneHover=HasMouse && ContainsMapPoint(Z.Boundary,MouseWorld);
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
