// Copyright Epic Games, Inc. All Rights Reserved.


#include "Variant_Shooter/ShooterPlayerController.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "InputMappingContext.h"
#include "Kismet/GameplayStatics.h"
#include "GameFramework/PlayerStart.h"
#include "ShooterCharacter.h"
#include "ShooterBulletCounterUI.h"
#include "ProjectFG.h"
#include "Widgets/Input/SVirtualJoystick.h"
#include "World/FGWorldDirector.h"
#include "World/FGWorldHUD.h"
#include "Engine/Texture2D.h"
#include "GameFramework/CharacterMovementComponent.h"

void AShooterPlayerController::BeginPlay()
{
	Super::BeginPlay();
}

void AShooterPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	InputComponent->BindKey(EKeys::M,IE_Pressed,this,&AShooterPlayerController::ToggleWorldMap).bConsumeInput=false;
	InputComponent->BindKey(EKeys::S,IE_Pressed,this,&AShooterPlayerController::ShowWorldOverview).bConsumeInput=false;
	InputComponent->BindKey(EKeys::W,IE_Pressed,this,&AShooterPlayerController::ShowCurrentRegion).bConsumeInput=false;
	InputComponent->BindKey(EKeys::Q,IE_Pressed,this,&AShooterPlayerController::BrowsePreviousRegion).bConsumeInput=false;
	InputComponent->BindKey(EKeys::E,IE_Pressed,this,&AShooterPlayerController::BrowseNextRegion).bConsumeInput=false;
	InputComponent->BindKey(EKeys::LeftMouseButton,IE_Pressed,this,&AShooterPlayerController::ClickWorldMap).bConsumeInput=false;
	InputComponent->BindKey(EKeys::MouseScrollUp,IE_Pressed,this,&AShooterPlayerController::ZoomMapIn).bConsumeInput=false;
	InputComponent->BindKey(EKeys::MouseScrollDown,IE_Pressed,this,&AShooterPlayerController::ZoomMapOut).bConsumeInput=false;
	InputComponent->BindKey(EKeys::RightMouseButton,IE_Pressed,this,&AShooterPlayerController::BeginMapDrag).bConsumeInput=false;
	InputComponent->BindKey(EKeys::RightMouseButton,IE_Released,this,&AShooterPlayerController::EndMapDrag).bConsumeInput=false;
	InputComponent->BindKey(EKeys::F,IE_Pressed,this,&AShooterPlayerController::FitWorldMap).bConsumeInput=false;

	// only add IMCs for local player controllers
	if (IsLocalPlayerController())
	{
		AFGWorldDirector* WorldDirector=AFGWorldDirector::Find(GetWorld());
		if (bOpenWorldMapOnBeginPlay || (WorldDirector && WorldDirector->ActiveRegionIndex==INDEX_NONE))
		{
			FTimerHandle OpenMapTimer;
			GetWorldTimerManager().SetTimer(OpenMapTimer,this,&AShooterPlayerController::ToggleWorldMap,.5f,false);
		}
		// add the input mapping contexts
		if (UEnhancedInputLocalPlayerSubsystem* Subsystem = ULocalPlayer::GetSubsystem<UEnhancedInputLocalPlayerSubsystem>(GetLocalPlayer()))
		{
			for (UInputMappingContext* CurrentContext : DefaultMappingContexts)
			{
				Subsystem->AddMappingContext(CurrentContext, 0);
			}

			// only add these IMCs if we're not using mobile touch input
			if (!ShouldUseTouchControls())
			{
				for (UInputMappingContext* CurrentContext : MobileExcludedMappingContexts)
				{
					Subsystem->AddMappingContext(CurrentContext, 0);
				}
			}
		}

		if (ShouldUseTouchControls())
		{
			// spawn the mobile controls widget
			MobileControlsWidget = CreateWidget<UUserWidget>(this, MobileControlsWidgetClass);

			if (MobileControlsWidget)
			{
				// add the controls to the player screen
				MobileControlsWidget->AddToPlayerScreen(0);

			} else {

				UE_LOG(LogProjectFG, Error, TEXT("Could not spawn mobile controls widget."));

			}
		}

		// create the bullet counter widget and add it to the screen
		BulletCounterUI = CreateWidget<UShooterBulletCounterUI>(this, BulletCounterUIClass);

		if (BulletCounterUI)
		{
			BulletCounterUI->AddToPlayerScreen(0);

		} else {

			UE_LOG(LogProjectFG, Error, TEXT("Could not spawn bullet counter widget."));

		}
	}
}

void AShooterPlayerController::OnPossess(APawn* InPawn)
{
	Super::OnPossess(InPawn);

	// subscribe to the pawn's OnDestroyed delegate
	InPawn->OnDestroyed.AddDynamic(this, &AShooterPlayerController::OnPawnDestroyed);

	// is this a shooter character?
	if (AShooterCharacter* ShooterCharacter = Cast<AShooterCharacter>(InPawn))
	{
		// add the player tag
		ShooterCharacter->Tags.Add(PlayerPawnTag);

		// set the team
		ShooterCharacter->SetTeam(TeamByte);

		// subscribe to the pawn's delegates
		ShooterCharacter->OnBulletCountUpdated.AddDynamic(this, &AShooterPlayerController::OnBulletCountUpdated);
		ShooterCharacter->OnDamaged.AddDynamic(this, &AShooterPlayerController::OnPawnDamaged);

		// force update the life bar
		LastLifePercent=1.0f;
		ShooterCharacter->OnDamaged.Broadcast(1.0f);
	}
}

void AShooterPlayerController::OnPawnDestroyed(AActor* DestroyedActor)
{
	if (!HasAuthority() || IsActorBeingDestroyed() || !GetWorld() || GetWorld()->bIsTearingDown) { return; }
	// reset the bullet counter HUD
	if (IsValid(BulletCounterUI))
	{
		BulletCounterUI->BP_UpdateBulletCounter(0, 0);
	}
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld()); D && D->Regions.IsValidIndex(D->ActiveRegionIndex))
	{
		// Field starts use zone IDs, not the template arena's RED/BLUE tags.
		// Keep the current patrol spawn; a dedicated encounter returns to its
		// connected patrol zone so respawn never bypasses its single approach.
		int32 Zone=D->GetPlayerZone(this);
		if (D->Zones.IsValidIndex(Zone) && D->Zones[Zone].bDedicatedRaidZone)
		{
			const int32* Entry=D->Zones[Zone].Neighbors.FindByPredicate([D](int32 I){return D->Zones.IsValidIndex(I) && D->Zones[I].RegionIndex==D->ActiveRegionIndex && !D->Zones[I].bDedicatedRaidZone;});
			Zone=Entry ? *Entry : INDEX_NONE;
		}
		if (!D->Zones.IsValidIndex(Zone) || D->Zones[Zone].RegionIndex!=D->ActiveRegionIndex)
		{
			Zone=D->Zones.IndexOfByPredicate([D](const auto& Z){return Z.RegionIndex==D->ActiveRegionIndex && !Z.bDedicatedRaidZone;});
		}
		if (D->Zones.IsValidIndex(Zone) && CharacterClass)
		{
			FActorSpawnParameters Params;Params.SpawnCollisionHandlingOverride=ESpawnActorCollisionHandlingMethod::AdjustIfPossibleButAlwaysSpawn;
			const FTransform Transform(FRotator(0,GetControlRotation().Yaw,0),D->Zones[Zone].SpawnLocation);
			if (AShooterCharacter* Respawned=GetWorld()->SpawnActor<AShooterCharacter>(CharacterClass,Transform,Params)) { Possess(Respawned);return; }
		}
	}

	if (TeamByte < TeamTags.Num())
	{
		// find the player start
		TArray<AActor*> ActorList;
		UGameplayStatics::GetAllActorsOfClassWithTag(GetWorld(), APlayerStart::StaticClass(), TeamTags[TeamByte], ActorList);

		if (ActorList.Num() > 0)
		{
			// select a random player start
			AActor* RandomPlayerStart = ActorList[FMath::RandRange(0, ActorList.Num() - 1)];

			// spawn a character at the player start
			const FTransform SpawnTransform = RandomPlayerStart->GetActorTransform();

			if (AShooterCharacter* RespawnedCharacter = GetWorld()->SpawnActor<AShooterCharacter>(CharacterClass, SpawnTransform))
			{
				// possess the character
				Possess(RespawnedCharacter);
			}
		}
	}
}

void AShooterPlayerController::OnBulletCountUpdated(int32 MagazineSize, int32 Bullets)
{
	// update the UI
	if (BulletCounterUI)
	{
		BulletCounterUI->BP_UpdateBulletCounter(MagazineSize, Bullets);
	}
}

void AShooterPlayerController::OnPawnDamaged(float LifePercent)
{
	const bool bHealthLost=LifePercent<LastLifePercent-KINDA_SMALL_NUMBER;
	LastLifePercent=LifePercent;
	if (IsValid(BulletCounterUI))
	{
		if (bHealthLost) { BulletCounterUI->BP_Damaged(LifePercent); }
		else { BulletCounterUI->UpdateHealthOnly(LifePercent); }
	}
}

bool AShooterPlayerController::ShouldUseTouchControls() const
{
	// are we on a mobile platform? Should we force touch?
	return SVirtualJoystick::ShouldDisplayTouchInterface() || bForceTouchControls;
}

void AShooterPlayerController::SetTeam(uint8 Team)
{
	TeamByte = Team;

	// if we already have a pawn, set its team
	if (AShooterCharacter* ShooterCharacter = Cast<AShooterCharacter>(GetPawn()))
	{
		ShooterCharacter->SetTeam(Team);
	}
}

void AShooterPlayerController::ToggleWorldMap()
{
	if (!IsLocalPlayerController()) { return; }
	AFGWorldDirector* Director=AFGWorldDirector::Find(GetWorld());
	if (!Director) { return; }
	if (bWorldMapOpen) { CloseWorldMap(); return; }
	bWorldMapOpen=true;
	const int32 Zone=Director->GetPlayerZone(this);
	MapRegion=Director->Zones.IsValidIndex(Zone) ? Director->Zones[Zone].RegionIndex : INDEX_NONE;
	InitializeRegionalMapView();
	if (AShooterCharacter* ShooterPawn=Cast<AShooterCharacter>(GetPawn()))
	{
		ShooterPawn->DoStopFiring();
		ShooterPawn->DoStopAiming();
		ShooterPawn->DoStopSprinting();
		ShooterPawn->GetCharacterMovement()->StopMovementImmediately();
		ShooterPawn->DisableInput(this);
	}
	SetIgnoreMoveInput(true);
	SetIgnoreLookInput(true);
	bShowMouseCursor=true;
	if (BulletCounterUI) { BulletCounterUI->SetVisibility(ESlateVisibility::Collapsed); }
	if (MobileControlsWidget) { MobileControlsWidget->SetVisibility(ESlateVisibility::Collapsed); }
	FInputModeGameAndUI Mode;
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	Mode.SetHideCursorDuringCapture(false);
	SetInputMode(Mode);
}

void AShooterPlayerController::CloseWorldMap()
{
	if (!bWorldMapOpen) { return; }
	bWorldMapOpen=false;
	bDraggingMap=false;
	if (GetPawn()) { GetPawn()->EnableInput(this); }
	SetIgnoreMoveInput(false);
	SetIgnoreLookInput(false);
	bShowMouseCursor=false;
	if (BulletCounterUI) { BulletCounterUI->SetVisibility(ESlateVisibility::Visible); }
	if (MobileControlsWidget) { MobileControlsWidget->SetVisibility(ESlateVisibility::Visible); }
	SetInputMode(FInputModeGameOnly());
}

void AShooterPlayerController::ShowWorldOverview() { if (bWorldMapOpen) { MapRegion=INDEX_NONE; } }

void AShooterPlayerController::ShowCurrentRegion()
{
	if (!bWorldMapOpen || MapRegion!=INDEX_NONE) { return; }
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld()))
	{
		const int32 Z=D->GetPlayerZone(this);
		if (D->Zones.IsValidIndex(Z)) { MapRegion=D->Zones[Z].RegionIndex; InitializeRegionalMapView(); }
	}
}

void AShooterPlayerController::SelectMapRegion(int32 RegionIndex)
{
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld()))
	{
		if (bWorldMapOpen && D->Regions.IsValidIndex(RegionIndex) && MapRegion!=RegionIndex) { MapRegion=RegionIndex; InitializeRegionalMapView(); }
	}
}

void AShooterPlayerController::BrowsePreviousRegion()
{
	if (bWorldMapOpen && MapRegion>0) { SelectMapRegion(MapRegion-1); }
}

void AShooterPlayerController::BrowseNextRegion()
{
	if (bWorldMapOpen && MapRegion!=INDEX_NONE) { SelectMapRegion(MapRegion+1); }
}

void AShooterPlayerController::ClickWorldMap()
{
	if (bWorldMapOpen) { if (AFGWorldHUD* HUD=Cast<AFGWorldHUD>(GetHUD())) { HUD->SelectAtCursor(); } }
}

void AShooterPlayerController::InitializeRegionalMapView()
{
	MapPan=FVector2D::ZeroVector; bDraggingMap=false; MapZoom=1;
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (!D || !D->Regions.IsValidIndex(MapRegion)) { return; }
	ClampMapPan();
}

void AShooterPlayerController::ClampMapPan()
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	if (!D || !D->Regions.IsValidIndex(MapRegion)) { MapPan=FVector2D::ZeroVector; return; }
	int32 W=0,H=0; GetViewportSize(W,H); if (W<=0 || H<=0) { return; }
	MapZoom=FMath::Clamp(MapZoom,1.0f,GetMapMaximumZoom());
	const FVector2D Limit((MapZoom-1)*.5f);
	MapPan.X=FMath::Clamp(MapPan.X,-Limit.X,Limit.X); MapPan.Y=FMath::Clamp(MapPan.Y,-Limit.Y,Limit.Y);
}

void AShooterPlayerController::ChangeMapZoom(float Steps)
{
	if (!bWorldMapOpen || MapRegion==INDEX_NONE) { return; }
	const float Previous=MapZoom; MapZoom=FMath::Clamp(MapZoom*FMath::Pow(1.2f,Steps),1.0f,GetMapMaximumZoom());
	int32 W=0,H=0; GetViewportSize(W,H); float X=0,Y=0;
	if (W>0 && H>0 && GetMousePosition(X,Y))
	{
		const FVector2D View(W,H),Center(W*.5f,H*.5f);
		const FVector2D Cursor((X-Center.X)/View.X,(Y-Center.Y)/View.Y);
		MapPan=Cursor+(MapPan-Cursor)*(MapZoom/Previous);
	}
	ClampMapPan();
}

void AShooterPlayerController::PanWorldMap(FVector2D ScreenDelta)
{
	if (!bWorldMapOpen || MapRegion==INDEX_NONE) { return; }
	int32 W=0,H=0; GetViewportSize(W,H); if (W<=0 || H<=0) { return; }
	MapPan+=FVector2D(ScreenDelta.X/W,ScreenDelta.Y/H); ClampMapPan();
}

void AShooterPlayerController::FitWorldMap()
{
	if (bWorldMapOpen) { MapZoom=GetMapMinimumZoom(); MapPan=FVector2D::ZeroVector; bDraggingMap=false; }
}

float AShooterPlayerController::GetMapMinimumZoom() const
{
	return 1;
}

float AShooterPlayerController::GetMapMaximumZoom() const
{
	const AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	int32 W=0,H=0; GetViewportSize(W,H);
	if (!D || !D->Regions.IsValidIndex(MapRegion) || W<=0 || H<=0) { return 1; }
	const UTexture2D* Texture=D->Regions[MapRegion].MapTexture;
	if (!Texture) { return 1; }
	return FMath::Clamp(FMath::Min(Texture->GetSizeX()/float(W),Texture->GetSizeY()/float(H)),1.0f,4.0f);
}

void AShooterPlayerController::BeginMapDrag()
{
	float X=0,Y=0; bDraggingMap=bWorldMapOpen && MapRegion!=INDEX_NONE && GetMousePosition(X,Y);
	LastMapMouse=FVector2D(X,Y);
}

void AShooterPlayerController::PlayerTick(float DeltaSeconds)
{
	Super::PlayerTick(DeltaSeconds);
	if (bWorldMapOpen) { ClampMapPan(); }
	if (bDraggingMap && bWorldMapOpen)
	{
		float X=0,Y=0;
		if (GetMousePosition(X,Y)) { const FVector2D Mouse(X,Y); PanWorldMap(Mouse-LastMapMouse); LastMapMouse=Mouse; }
	}
}

void AShooterPlayerController::RequestWorldTravel(int32 ZoneIndex)
{
	if (bWorldMapOpen) { GetWorldTimerManager().SetTimerForNextTick(FTimerDelegate::CreateWeakLambda(this,[this,ZoneIndex](){ServerTravelToWorldSpawn(ZoneIndex);})); }
}

void AShooterPlayerController::ServerTravelToWorldSpawn_Implementation(int32 ZoneIndex)
{
	if (!HasAuthority()) { return; }
	AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());
	const float Now=GetWorld()->GetTimeSeconds();
	const bool bAllowed=D && Now-LastWorldTravelTime>=1.0f;
	const bool bSuccess=bAllowed && D->TravelToSpawn(this,ZoneIndex);
	if (bSuccess) { LastWorldTravelTime=Now; }
	ClientWorldTravelFinished(bSuccess);
}

void AShooterPlayerController::ClientWorldTravelFinished_Implementation(bool bSuccess)
{
	if (bSuccess) { CloseWorldMap(); }
}

void AShooterPlayerController::RequestPartyInvite(APlayerState* Target)
{
	GetWorldTimerManager().SetTimerForNextTick(FTimerDelegate::CreateWeakLambda(this,[this,Target](){ServerInviteToParty(Target);}));
}
void AShooterPlayerController::RespondToPartyInvite(bool bAccept)
{
	GetWorldTimerManager().SetTimerForNextTick(FTimerDelegate::CreateWeakLambda(this,[this,bAccept](){ServerRespondToPartyInvite(bAccept);}));
}
void AShooterPlayerController::LeaveParty()
{
	GetWorldTimerManager().SetTimerForNextTick(this,&AShooterPlayerController::ServerLeaveParty);
}
void AShooterPlayerController::ServerInviteToParty_Implementation(APlayerState* Target)
{
	if (!HasAuthority() || GetWorld()->GetTimeSeconds()-LastPartyInviteTime<1) { return; }
	LastPartyInviteTime=GetWorld()->GetTimeSeconds();
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());D && D->InviteToParty(this,Target))
	{
		for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It)
		{
			if (AShooterPlayerController* PC=Cast<AShooterPlayerController>(It->Get());PC && PC->PlayerState==Target) { PC->ClientPartyInvitation(PlayerState);break; }
		}
	}
}
void AShooterPlayerController::ServerRespondToPartyInvite_Implementation(bool bAccept)
{
	if (!HasAuthority()) { return; }
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->RespondToPartyInvite(this,bAccept); }
	ClientPartyInvitation(nullptr);
}
void AShooterPlayerController::ServerLeaveParty_Implementation()
{
	if (HasAuthority()) { if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->LeaveParty(this); } }
}
void AShooterPlayerController::ClientPartyInvitation_Implementation(APlayerState* Inviter) { PendingPartyInviter=Inviter; }
