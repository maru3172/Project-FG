#include "World/FGWorldHUD.h"
#include "World/FGWorldDirector.h"
#include "World/FGFieldRaidSite.h"
#include "World/FGFieldRaidBoss.h"
#include "World/FGHoverBikeComponent.h"
#include "EngineUtils.h"
#include "ShooterCharacter.h"
#include "ShooterNPC.h"
#include "ShooterPlayerController.h"
#include "Engine/Canvas.h"
#include "Engine/Font.h"
#include "Engine/Engine.h"
#include "Misc/App.h"
#include "Engine/Texture2D.h"
#include "TextureResource.h"
#include "CanvasItem.h"
#include "Fonts/SlateFontInfo.h"
#include "UObject/ConstructorHelpers.h"
#include "HAL/IConsoleManager.h"
#include "GameFramework/GameStateBase.h"
#include "GameFramework/PlayerState.h"
#include "World/FGRegionalActivity.h"

namespace
{
	TAutoConsoleVariable<int32> WorldDebug(TEXT("fg.WorldDebug"),0,TEXT("Show phase information for development debugging."),ECVF_Cheat);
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
	static ConstructorHelpers::FObjectFinder<UTexture2D> Continent(TEXT("/Game/World/Prototype/Maps/T_WorldContinent.T_WorldContinent"));
	ContinentTexture=Continent.Object;
}

void AFGWorldHUD::BeginPlay()
{
	Super::BeginPlay();
	if (!MapFont && GEngine && !IsRunningDedicatedServer() && FApp::CanEverRender())
	{
		MapFont=UEngine::GetMediumFont();
		ensureMsgf(IsValid(MapFont),TEXT("Engine font unavailable when the world HUD begins play."));
	}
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
	PartyHits.Reset();
	AShooterPlayerController* PC=Cast<AShooterPlayerController>(PlayerOwner);
	AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (!Canvas || !PC || !D) { Super::DrawHUD(); return; }
	if (PC->IsWorldMapOpen()) { DrawWorldMap(D,PC);DrawSessionOverlay(PC); return; }
	Super::DrawHUD();
	if (PC->IsPartyPanelOpen()) { DrawPartyPanel(D,PC);DrawSessionOverlay(PC);return; }
	DrawSessionOverlay(PC);
	DrawLocalMinimap(D,PC);
	const float S=Canvas->ClipY/900.0f;
	AFGRegionalActivity* NearestActivity=nullptr;float NearestDistance=4200;
	for (TActorIterator<AFGRegionalActivity> It(GetWorld());It;++It)
	{
		if (!PC->GetPawn() || !D->IsVisibleTo(*It,PC) || !It->IsAvailable()) { continue; }
		const float Distance=FVector::Dist2D(PC->GetPawn()->GetActorLocation(),It->GetActorLocation());
		if (Distance<NearestDistance) { NearestDistance=Distance;NearestActivity=*It; }
	}
	if (NearestActivity)
	{
		const FLinearColor Color=NearestActivity->bPublic ? FLinearColor(1,.77f,.32f) : FLinearColor(.56f,.9f,.87f);
		Text((NearestActivity->bPublic ? TEXT("공개 이벤트 · ") : TEXT("지역 활동 · "))+NearestActivity->GetTitle(),{44*S,205*S},FMath::RoundToInt(19*S),Color);
		Text(NearestActivity->GetObjectiveText(),{44*S,235*S},FMath::RoundToInt(15*S),FLinearColor::White);
		if (NearestActivity->IsRunning()) { Text(FString::Printf(TEXT("%d초"),FMath::Max(0,FMath::CeilToInt(NearestActivity->Deadline-D->GetWorldTime()))),{44*S,260*S},FMath::RoundToInt(13*S),Color); }
		else if (!NearestActivity->bPublic && NearestActivity->State==EFGActivityState::Failed && NearestActivity->NextAvailableTime>D->GetWorldTime()) { Text(FString::Printf(TEXT("다시 참여 · %d초"),FMath::CeilToInt(NearestActivity->NextAvailableTime-D->GetWorldTime())),{44*S,260*S},FMath::RoundToInt(13*S),Color); }
		for (const AFGActivityObjective* Target:NearestActivity->Objectives)
		{
			FVector2D Point;
			if (IsValid(Target) && !Target->bResolved && PC->ProjectWorldLocationToScreen(Target->GetActorLocation()+FVector(0,0,130),Point) && Point.X>15 && Point.Y>15 && Point.X<Canvas->ClipX-15 && Point.Y<Canvas->ClipY-15)
			{
				DrawLine(Point.X-6*S,Point.Y,Point.X,Point.Y-6*S,Color,2*S);DrawLine(Point.X,Point.Y-6*S,Point.X+6*S,Point.Y,Color,2*S);
				Text(FString::Printf(TEXT("%d m"),FMath::RoundToInt32(FVector::Dist(PC->GetPawn()->GetActorLocation(),Target->GetActorLocation())/100)),Point+FVector2D(10*S,-7*S),FMath::RoundToInt(12*S),Color);
			}
		}
	}
	if (AShooterCharacter* Player=Cast<AShooterCharacter>(PC->GetPawn());Player && D->Regions.IsValidIndex(D->ActiveRegionIndex))
	{
		const UFGHoverBikeComponent* Bike=Player->GetHoverBike();
		if (Bike && Bike->IsMounted())
		{
			Text(TEXT("호버바이크"),{36*S,Canvas->ClipY-140*S},FMath::RoundToInt(15*S),FLinearColor(.56f,.92f,.85f));
			Text(FString::Printf(TEXT("%03d km/h%s"),FMath::RoundToInt32(Player->GetVelocity().Size2D()*.036f),Bike->IsBoosting() ? TEXT(" · 부스트") : TEXT("")),{36*S,Canvas->ClipY-112*S},FMath::RoundToInt(28*S),FLinearColor::White);
			Text(Bike->GetStatusText().ToString(),{36*S,Canvas->ClipY-69*S},FMath::RoundToInt(13*S),FLinearColor(.8f,.88f,.9f));
			DrawRect(FLinearColor(.02f,.04f,.045f,.8f),36*S,Canvas->ClipY-38*S,260*S,6*S);
			DrawRect(FLinearColor(.4f,.9f,.74f),36*S,Canvas->ClipY-38*S,260*S*Player->GetCurrentHealth()/FMath::Max(1.0f,Player->GetMaxHealth()),6*S);
		}
		else if (Bike) { Text(Bike->GetStatusText().ToString(),{36*S,Canvas->ClipY-145*S},FMath::RoundToInt(12*S),FLinearColor(.7f,.84f,.82f)); }
	}
	if (PC->GetPawn())
	{
		for (TActorIterator<AFGFieldRaidSite> It(GetWorld());It;++It)
		{
			const AFGFieldRaidSite* Site=*It;
			if (!D->IsVisibleTo(Site,PC)) { continue; }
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
			const float Health=Boss->GetHealthFraction(),Tail=Boss->GetDamageTrailFraction();
			const FLinearColor HealthColor=Boss->IsEnraged() ? FLinearColor(.95f,.3f,.14f) : FLinearColor(.95f,.58f,.17f);
			if (Tail>Health)
			{
				const FLinearColor TrailColor=FMath::Lerp(HealthColor,FLinearColor(1,.86f,.58f,.65f),Boss->GetDamageTrailTint());
				DrawRect(TrailColor,X+Width*Health,Y,Width*(Tail-Health),13*S);
			}
			DrawRect(HealthColor,X,Y,Width*Health,13*S);
			if (Tail>Health) { DrawLine(X+Width*Health,Y,X+Width*Health,Y+13*S,FLinearColor(1,1,.9f,.85f),FMath::Max(1.0f,1.5f*S)); }
			Text(FString::Printf(TEXT("%.0f / %.0f"),Boss->CurrentHP,Boss->GetMaxHealth()),{X+Width-155*S,Y-24*S},FMath::Max(11,FMath::RoundToInt(13*S)),FLinearColor::White);
			Text(FString::Printf(TEXT("권장 3명 이상 · 현재 %d명%s"),Site->ParticipantCount,Boss->IsEnraged() ? TEXT(" · 격노") : TEXT(" · 솔로 도전 가능")),{X,Y+30*S},FMath::RoundToInt(12*S),FLinearColor(.8f,.85f,.87f));
			return;
		}
	}
	for (const auto& Activity:D->RegionalActivities)
	{
		if (Activity.RegionIndex!=D->ActiveRegionIndex || !D->Zones.IsValidIndex(Activity.ZoneIndex)) { continue; }
		const bool Active=D->IsRegionalActivityActive(Activity.ZoneIndex);
		const int32 Seconds=FMath::Max(0,FMath::CeilToInt((Active ? Activity.EndTime : Activity.StartTime)-D->GetWorldTime()));
		Text(FString::Printf(TEXT("지역 · %s · %s  %s %d초"),*AFGRegionalActivity::GetKindTitle(static_cast<EFGActivityKind>(Activity.RegionIndex)),*D->Zones[Activity.ZoneIndex].Name.ToString(),Active ? TEXT("남은") : TEXT("시작까지"),Seconds),{44*S,150*S},FMath::RoundToInt(13*S),FLinearColor(.56f,.9f,.87f));
	}
	for (const auto& Event : D->PublicEvents)
	{
		if (Event.RegionIndex==D->ActiveRegionIndex && D->Zones.IsValidIndex(Event.ZoneIndex) && D->IsEventActive(Event.ZoneIndex))
		{
			const float Y=(115+Event.RegionIndex*27)*S;
			Text(FString::Printf(TEXT("공개 · %s · %s  %d초"),*AFGRegionalActivity::GetKindTitle(Event.ActivityKind),*D->Zones[Event.ZoneIndex].Name.ToString(),FMath::CeilToInt(Event.EndTime-D->GetWorldTime())),{44*S,Y},FMath::RoundToInt(14*S),FLinearColor(1,.77f,.32f));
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
	const FVector Forward=FRotator(0,PC->GetControlRotation().Yaw,0).Vector(),Right(-Forward.Y,Forward.X,0);
	const FVector2D Span=Region.Maximum-Region.Minimum;
	bool bDebug=false;
#if !UE_BUILD_SHIPPING
	bDebug=WorldDebug.GetValueOnGameThread()!=0;
#endif
	DrawRect(FLinearColor(.006f,.014f,.02f,.94f),X-4,Y-4,Size+8,Size+(bDebug ? 69 : 47));
	if (MinimapRegion!=D->ActiveRegionIndex || !ActiveMinimapTexture)
	{
		ActiveMinimapTexture=Region.MinimapTexture.LoadSynchronous();
		if (!ActiveMinimapTexture) { ActiveMinimapTexture=Region.MapTexture; }
		MinimapRegion=D->ActiveRegionIndex;
	}
	if (ActiveMinimapTexture && ActiveMinimapTexture->GetResource() && Span.X>0 && Span.Y>0)
	{
		const FVector2D Corners[]={{-1,-1},{1,-1},{1,1},{-1,1}};
		FVector2D Positions[4],UVs[4];
		for (int32 I=0;I<4;++I)
		{
			Positions[I]=FVector2D(X,Y)+(Corners[I]+FVector2D(1))*Size*.5f;
			const FVector World=Center+Right*Corners[I].X*Range-Forward*Corners[I].Y*Range;
			UVs[I]={(World.X-Region.Minimum.X)/Span.X,(Region.Maximum.Y-World.Y)/Span.Y};
		}
		TArray<FCanvasUVTri> Triangles;
		for (int32 I=1;I<3;++I)
		{
			FCanvasUVTri T;T.V0_Pos=Positions[0];T.V1_Pos=Positions[I];T.V2_Pos=Positions[I+1];
			T.V0_UV=UVs[0];T.V1_UV=UVs[I];T.V2_UV=UVs[I+1];T.V0_Color=T.V1_Color=T.V2_Color=FLinearColor::White;Triangles.Add(T);
		}
		FCanvasTriangleItem Terrain(Triangles,ActiveMinimapTexture->GetResource());Terrain.BlendMode=SE_BLEND_Opaque;Canvas->DrawItem(Terrain);
	}
	const FLinearColor Frame(.6f,.72f,.75f,.8f),Enemy(.98f,.22f,.2f),BossColor(1,.73f,.24f),Friend(.3f,.95f,.92f);
	DrawLine(X,Y,X+Size,Y,Frame,1);DrawLine(X+Size,Y,X+Size,Y+Size,Frame,1);
	DrawLine(X+Size,Y+Size,X,Y+Size,Frame,1);DrawLine(X,Y+Size,X,Y,Frame,1);
	auto Project=[&](FVector P){const FVector Delta=P-Center;return FVector2D(X+Size*.5f+FVector::DotProduct(Delta,Right)/Range*Size*.5f,Y+Size*.5f-FVector::DotProduct(Delta,Forward)/Range*Size*.5f);};
	auto Visible=[&](FVector2D P){return P.X>X+5 && P.Y>Y+5 && P.X<X+Size-5 && P.Y<Y+Size-5;};
	for (TActorIterator<AFGRegionalActivity> It(GetWorld());It;++It)
	{
		if (!D->IsVisibleTo(*It,PC) || !It->IsAvailable()) { continue; }
		const FVector2D A=Project(It->GetActorLocation());if (!Visible(A)) { continue; }
		const FLinearColor C=It->bPublic ? FLinearColor(1,.77f,.32f) : FLinearColor(.4f,.9f,.85f);
		DrawLine(A.X-5,A.Y,A.X,A.Y-5,C,2);DrawLine(A.X,A.Y-5,A.X+5,A.Y,C,2);DrawLine(A.X+5,A.Y,A.X,A.Y+5,C,2);DrawLine(A.X,A.Y+5,A.X-5,A.Y,C,2);
		for (const AFGActivityObjective* Target:It->Objectives) { if (IsValid(Target) && !Target->bResolved) { const FVector2D P=Project(Target->GetActorLocation());if (Visible(P)) { DrawRect(C,P.X-2,P.Y-2,4,4); } } }
	}
	for (TActorIterator<AShooterNPC> It(GetWorld());It;++It)
	{
		if (!D->IsVisibleTo(*It,PC)) { continue; }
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
		if (!D->IsVisibleTo(*It,PC)) { continue; }
		if (*It==PC->GetPawn() || It->IsDead()) { continue; }
		const FVector2D P=Project(It->GetActorLocation());if (Visible(P)) { DrawRect(Friend,P.X-2.5f,P.Y-2.5f,5,5); }
	}
	const FVector2D P=Project(Center);
	const FVector2D F(0,-1),Side(1,0),Tip=P+F*10,A=P-F*6+Side*6,B=P-F*6-Side*6;
	const TPair<FVector2D,FVector2D> Edges[]={{Tip,A},{A,B},{B,Tip}};
	for (const auto& Edge : Edges)
	{
		DrawLine(Edge.Key.X,Edge.Key.Y,Edge.Value.X,Edge.Value.Y,FLinearColor::Black,4);
		DrawLine(Edge.Key.X,Edge.Key.Y,Edge.Value.X,Edge.Value.Y,FLinearColor::White,2);
	}
	const FVector2D North=Project(Center+FVector(0,Range*.80f,0));
	Text(TEXT("N"),North-FVector2D(4,6),12,FLinearColor::White);
	const int32 Zone=D->GetPlayerZone(PC);
	Text(D->Zones.IsValidIndex(Zone) ? D->Zones[Zone].Name.ToString() : Region.Name.ToString(),{X+5,Y+Size+5},FMath::Max(11,FMath::RoundToInt(13*S)),FLinearColor::White);
	DrawLine(X+8,Y+Size+34,X+8+Size*.25f,Y+Size+34,Frame,1);
	Text(TEXT("50 m"),{X+Size*.25f+15,Y+Size+26},10,FLinearColor(.7f,.8f,.84f));
	if (bDebug) { Text(FString::Printf(TEXT("위상 %02d"),D->GetPlayerPhase(PC)+1),{X+5,Y+Size+47},10,FLinearColor(.7f,.8f,.84f)); }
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
	const bool HasMapFrame=Region.MapMaximum.X>Region.MapMinimum.X && Region.MapMaximum.Y>Region.MapMinimum.Y;
	const FVector2D MapMin=HasMapFrame ? Region.MapMinimum : Region.Minimum,MapMax=HasMapFrame ? Region.MapMaximum : Region.Maximum;
	const FVector2D Span=MapMax-MapMin;
	const FVector2D Scale=FVector2D(Width/Span.X,Height/Span.Y)*PC->GetMapZoom();
	const FVector2D Size=Span*Scale,Origin=FVector2D(Left+(Width-Size.X)*.5f,Top+(Height-Size.Y)*.5f)+PC->GetMapPan()*FVector2D(Width,Height);
	auto Project=[&](FVector2D P){return Origin+FVector2D((P.X-MapMin.X)*Scale.X,(MapMax.Y-P.Y)*Scale.Y);};
	auto Visible=[&](FVector2D P,float Margin=0){return P.X>=Left+Margin && P.X<=Left+Width-Margin && P.Y>=Top+Margin && P.Y<=Top+Height-Margin;};
	auto MarkerVisible=[&](FVector2D P,float Margin){return Visible(P,Margin) && !(P.X<320*S && P.Y<105*S) && P.Y<H-112*S;};
	float MouseX=0,MouseY=0;
	const bool HasMouse=PC->GetMousePosition(MouseX,MouseY);
	const FVector2D MouseWorld(MapMin.X+(MouseX-Origin.X)/Scale.X,MapMax.Y-(MouseY-Origin.Y)/Scale.Y);
	if (Region.MapTexture)
	{
		const float X=FMath::Max(float(Origin.X),Left),Y=FMath::Max(float(Origin.Y),Top);
		const float Right=FMath::Min(float(Origin.X+Size.X),Left+Width),Bottom=FMath::Min(float(Origin.Y+Size.Y),Top+Height);
		if (Right>X && Bottom>Y) { DrawTexture(Region.MapTexture,X,Y,Right-X,Bottom-Y,(X-Origin.X)/Size.X,(Y-Origin.Y)/Size.Y,(Right-X)/Size.X,(Bottom-Y)/Size.Y,FLinearColor::White,BLEND_Opaque); }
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
		if (!D->bRegionalActivitiesEnabled && D->IsEventActive(I) && MarkerVisible(Project(FVector2D(Z.EventLocation)),24*S))
		{
			const FVector2D E=Project(FVector2D(Z.EventLocation));
			const float Radius=(13+3*FMath::Sin(D->GetWorldTime()*3))*S;
			DrawLine(E.X-Radius,E.Y,E.X,E.Y-Radius,Gold,2*S); DrawLine(E.X,E.Y-Radius,E.X+Radius,E.Y,Gold,2*S);
			DrawLine(E.X+Radius,E.Y,E.X,E.Y+Radius,Gold,2*S); DrawLine(E.X,E.Y+Radius,E.X-Radius,E.Y,Gold,2*S);
			Text(TEXT("공개 이벤트"),E+FVector2D(20*S,-8*S),FMath::RoundToInt(14*S),Gold);
		}
	}
	for (TActorIterator<AFGRegionalActivity> It(GetWorld());It;++It)
	{
		if (!D->Zones.IsValidIndex(It->ZoneIndex) || D->Zones[It->ZoneIndex].RegionIndex!=PC->GetMapRegion() || !It->IsAvailable()) { continue; }
		// Other zones have not assigned this player a phase yet. Show their
		// shared physical site once, using the phase-zero representative.
		const int32 VisiblePhase=It->ZoneIndex==D->GetPlayerZone(PC) ? D->GetPlayerPhase(PC) : 0;
		if (It->PhaseIndex!=VisiblePhase) { continue; }
		const FVector2D P=Project(FVector2D(It->GetActorLocation()));if (!MarkerVisible(P,25*S)) { continue; }
		const FLinearColor C=It->bPublic ? Gold : FLinearColor(.4f,.9f,.85f);
		DrawLine(P.X-8*S,P.Y,P.X,P.Y-8*S,C,2*S);DrawLine(P.X,P.Y-8*S,P.X+8*S,P.Y,C,2*S);DrawLine(P.X+8*S,P.Y,P.X,P.Y+8*S,C,2*S);DrawLine(P.X,P.Y+8*S,P.X-8*S,P.Y,C,2*S);
		Text((It->bPublic ? TEXT("공개 · ") : TEXT(""))+It->GetTitle(),P+FVector2D(13*S,-7*S),FMath::RoundToInt(12*S),C);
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
	if (PC->GetPawn() && D->ActiveRegionIndex==R)
	{
		const FVector2D P=Project(FVector2D(PC->GetPawn()->GetActorLocation()));
		if (Visible(P,12*S))
		{
		const FVector Forward=FRotator(0,PC->GetControlRotation().Yaw,0).Vector();
		const FVector2D F=FVector2D(Forward.X*Scale.X,-Forward.Y*Scale.Y).GetSafeNormal(),Side(-F.Y,F.X);
		const FVector2D Tip=P+F*13*S,A=P-F*7*S+Side*7*S,B=P-F*7*S-Side*7*S;
		const TPair<FVector2D,FVector2D> Edges[]={{Tip,A},{A,B},{B,Tip}};
		for (const auto& Edge : Edges)
		{
			DrawLine(Edge.Key.X,Edge.Key.Y,Edge.Value.X,Edge.Value.Y,FLinearColor::Black,5*S);
			DrawLine(Edge.Key.X,Edge.Key.Y,Edge.Value.X,Edge.Value.Y,FLinearColor(.3f,1,.85f),2.5f*S);
		}
		Text(TEXT("현재 위치"),P+FVector2D(-55*S,-30*S),FMath::RoundToInt(12*S),FLinearColor(.3f,1,.85f));
		}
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

void AFGWorldHUD::DrawSessionOverlay(AShooterPlayerController* PC)
{
	if (PC->bRegionTravelPending) { Text(TEXT("지역 이동 준비 중…"),{Canvas->ClipX*.5f-110,Canvas->ClipY-70},20,FLinearColor::White); }
	else if (GetWorld()->GetTimeSeconds()<PC->NoticeUntil) { Text(PC->SessionNotice.ToString(),{32,Canvas->ClipY-70},17,FLinearColor(1,.8f,.55f)); }
	else if (!PC->IsWorldMapOpen() && !PC->IsPartyPanelOpen())
	{
		Text(PC->PartyInviteName.IsEmpty() ? TEXT("P  파티") : PC->PartyInviteName.Left(18)+TEXT(" 님의 파티 초대 · P"),{Canvas->ClipX*.5f-80,Canvas->ClipY-34},16,FLinearColor(.85f,.9f,.95f));
	}
}

void AFGWorldHUD::DrawPartyPanel(AFGWorldDirector* D,AShooterPlayerController* PC)
{
	const float S=FMath::Clamp(FMath::Min(Canvas->ClipX/800,Canvas->ClipY/760),.55f,1.2f);
	const float W=600*S,H=650*S,X=(Canvas->ClipX-W)*.5f,Y=(Canvas->ClipY-H)*.5f;
	const int32 Font=FMath::Max(14,FMath::RoundToInt(18*S));
	const FLinearColor White(.94f,.96f,1),Muted(.6f,.67f,.74f),Accent(.4f,.85f,.78f);
	DrawRect(FLinearColor(0,0,0,.5f),0,0,Canvas->ClipX,Canvas->ClipY);DrawRect(FLinearColor(.025f,.04f,.055f,.98f),X,Y,W,H);
	Text(TEXT("파티"),{X+24*S,Y+20*S},FMath::Max(20,FMath::RoundToInt(28*S)),White);
	auto Button=[&](FString Label,float BX,float BY,float BW,int32 Action,APlayerState* Target=nullptr)
	{
		const FBox2D Bounds({BX,BY},{BX+BW,BY+31*S});float MX=0,MY=0;const bool Hover=PC->GetMousePosition(MX,MY) && Bounds.IsInside({MX,MY});
		DrawRect(Hover ? FLinearColor(.15f,.3f,.32f) : FLinearColor(.075f,.13f,.17f),BX,BY,BW,31*S);
		Text(Label,{BX+8*S,BY+5*S},Font,White);PartyHits.Add({Bounds,Action,Target});
	};
	Button(TEXT("닫기"),X+W-80*S,Y+20*S,60*S,0);
	APlayerState* LocalLeader=nullptr;
	for (const auto& M:D->Members) { if (M.Player==PC->PlayerState) { LocalLeader=M.PartyLeader;break; } }
	const bool InParty=PC->SessionPartyId.IsValid() || LocalLeader;
	const bool CanInvite=!InParty || (PC->SessionPartyId.IsValid() ? PC->SessionPartyLeaderId==PC->SessionPlayerId : LocalLeader==PC->PlayerState);
	float Top=Y+78*S;
	if (!PC->PartyInviteName.IsEmpty())
	{
		Text(PC->PartyInviteName.Left(24)+TEXT(" 님이 초대했습니다."),{X+24*S,Top},Font,Accent);
		Button(TEXT("수락"),X+24*S,Top+30*S,85*S,2);Button(TEXT("거절"),X+120*S,Top+30*S,85*S,3);Top+=80*S;
	}
	Button(TEXT("지역 플레이어"),X+24*S,Top,180*S,5);Button(TEXT("내 파티"),X+214*S,Top,125*S,6);
	if (InParty) { Button(TEXT("탈퇴"),X+W-110*S,Top,85*S,4); }
	Top+=46*S;
	TArray<APlayerState*> Locals;
	if (GetWorld()->GetGameState()) { for (APlayerState* State:GetWorld()->GetGameState()->PlayerArray) { if (State && State!=PC->PlayerState && !State->IsOnlyASpectator()) { Locals.Add(State); } } }
	TArray<FFGPartyRosterEntry> Roster=PC->PartyRoster;
	if (Roster.IsEmpty() && LocalLeader)
	{
		for (const auto& M:D->Members)
		{
			if (M.PartyLeader!=LocalLeader || !M.Player) { continue; }auto& Row=Roster.AddDefaulted_GetRef();Row.DisplayName=M.Player->GetPlayerName();Row.RegionIndex=D->Zones.IsValidIndex(M.ZoneIndex) ? D->Zones[M.ZoneIndex].RegionIndex : INDEX_NONE;
		}
	}
	const int32 Count=bPartyRosterTab ? Roster.Num() : Locals.Num();const int32 Pages=FMath::Max(1,FMath::DivideAndRoundUp(Count,8));PartyPage=FMath::Clamp(PartyPage,0,Pages-1);
	Text(bPartyRosterTab ? FString::Printf(TEXT("내 파티 · %d명"),Roster.Num()) : TEXT("현재 지역에서 함께할 플레이어"),{X+24*S,Top},Font,Muted);Top+=32*S;
	if (Count==0) { Text(bPartyRosterTab ? TEXT("참여 중인 파티가 없습니다.") : TEXT("이 지역에 다른 플레이어가 없습니다."),{X+24*S,Top+14*S},Font,Muted); }
	for (int32 I=PartyPage*8;I<FMath::Min(Count,(PartyPage+1)*8);++I)
	{
		const float RowY=Top+(I-PartyPage*8)*38*S;DrawRect(FLinearColor(.045f,.07f,.09f),X+20*S,RowY,W-40*S,34*S);
		if (bPartyRosterTab)
		{
			const auto& Entry=Roster[I];Text(Entry.DisplayName.Left(22),{X+30*S,RowY+5*S},Font,White);
			const FString Region=D->Regions.IsValidIndex(Entry.RegionIndex) ? D->Regions[Entry.RegionIndex].Name.ToString() : TEXT("이동 중");Text(Region,{X+W-220*S,RowY+5*S},Font,Accent);
		}
		else
		{
			APlayerState* State=Locals[I];bool Busy=false;
			for (const auto& M:D->Members) { if (M.Player==State) { Busy=M.PartyId.IsValid() || M.PartyLeader!=nullptr;break; } }
			Text(State->GetPlayerName().Left(22),{X+30*S,RowY+5*S},Font,White);
			if (CanInvite && !Busy) { Button(TEXT("초대"),X+W-110*S,RowY+1*S,85*S,1,State); }
			else { Text(Busy ? TEXT("파티 참여 중") : TEXT("파티장만 초대"),{X+W-180*S,RowY+5*S},Font,Muted); }
		}
	}
	Button(TEXT("이전"),X+24*S,Y+H-52*S,80*S,7);Button(TEXT("다음"),X+W-104*S,Y+H-52*S,80*S,8);
	Text(FString::Printf(TEXT("%d / %d"),PartyPage+1,Pages),{X+W*.5f-22*S,Y+H-45*S},Font,Muted);
}

void AFGWorldHUD::SelectPartyAtCursor()
{
	AShooterPlayerController* PC=Cast<AShooterPlayerController>(PlayerOwner);float X=0,Y=0;
	if (!PC || !PC->IsPartyPanelOpen() || !PC->GetMousePosition(X,Y)) { return; }
	for (const auto& Hit:PartyHits)
	{
		if (!Hit.Bounds.IsInside({X,Y})) { continue; }
		switch (Hit.Action)
		{
		case 0:PC->TogglePartyPanel();break;
		case 1:PC->RequestPartyInvite(Hit.Target.Get());break;
		case 2:PC->RespondToPartyInvite(true);break;
		case 3:PC->RespondToPartyInvite(false);break;
		case 4:PC->LeaveParty();break;
		case 5:bPartyRosterTab=false;PartyPage=0;break;
		case 6:bPartyRosterTab=true;PartyPage=0;break;
		case 7:PartyPage=FMath::Max(0,PartyPage-1);break;
		case 8:++PartyPage;break;
		}return;
	}
}
