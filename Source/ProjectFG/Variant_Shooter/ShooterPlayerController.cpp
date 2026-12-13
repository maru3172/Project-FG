// Copyright Epic Games, Inc. All Rights Reserved.


#include "Variant_Shooter/ShooterPlayerController.h"
#include "EnhancedInputSubsystems.h"
#include "Engine/LocalPlayer.h"
#include "InputMappingContext.h"
#include "Kismet/GameplayStatics.h"
#include "GameFramework/PlayerStart.h"
#include "ShooterCharacter.h"
#include "ShooterWeapon.h"
#include "ShooterBulletCounterUI.h"
#include "ShooterFeedbackHUD.h"
#include "ProjectFG.h"
#include "Widgets/Input/SVirtualJoystick.h"
#include "World/FGWorldDirector.h"
#include "World/FGWorldHUD.h"
#include "Engine/Texture2D.h"
#include "GameFramework/CharacterMovementComponent.h"
#include "World/FGLocalSessionSubsystem.h"
#include "Net/UnrealNetwork.h"
#include "GameFramework/PlayerState.h"
#include "World/FGRegionalActivity.h"

void AShooterPlayerController::BeginPlay()
{
	Super::BeginPlay();
	if (HasAuthority() && !SessionPlayerId.IsValid()) { SessionPlayerId=FGuid::NewGuid(); }
}

void AShooterPlayerController::SetupInputComponent()
{
	Super::SetupInputComponent();
	InputComponent->BindKey(EKeys::P,IE_Pressed,this,&AShooterPlayerController::TogglePartyPanel);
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
	InputComponent->BindKey(EKeys::T, IE_Pressed, this, &AShooterPlayerController::ToggleWeaponTuningPanel).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Escape, IE_Pressed, this, &AShooterPlayerController::CloseWeaponTuningPanel).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Up, IE_Pressed, this, &AShooterPlayerController::FocusPreviousTuningControl).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Down, IE_Pressed, this, &AShooterPlayerController::FocusNextTuningControl).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Enter, IE_Pressed, this, &AShooterPlayerController::ConfirmTuningControl).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Gamepad_DPad_Up, IE_Pressed, this, &AShooterPlayerController::FocusPreviousTuningControl).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Gamepad_DPad_Down, IE_Pressed, this, &AShooterPlayerController::FocusNextTuningControl).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Gamepad_FaceButton_Bottom, IE_Pressed, this, &AShooterPlayerController::ConfirmTuningControl).bConsumeInput = false;
	InputComponent->BindKey(EKeys::Gamepad_FaceButton_Right, IE_Pressed, this, &AShooterPlayerController::CloseWeaponTuningPanel).bConsumeInput = false;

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
		ShooterCharacter->OnBulletCountUpdated.AddUniqueDynamic(this, &AShooterPlayerController::OnBulletCountUpdated);
		ShooterCharacter->OnDamaged.AddUniqueDynamic(this, &AShooterPlayerController::OnPawnDamaged);

		// force update the life bar
		LastLifePercent=1.0f;
		ShooterCharacter->OnDamaged.Broadcast(1.0f);
		RestoreArrivalWhenReady();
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
	CloseWeaponTuningPanel();
	if (bPartyPanelOpen) { TogglePartyPanel(); }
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
	else if (!bWorldMapOpen) { RequestActivityInteraction(); }
}

void AShooterPlayerController::RequestActivityInteraction()
{
	if (bWorldMapOpen || bPartyPanelOpen || bWeaponTuningPanelOpen || bRegionTravelPending) { return; }
	GetWorldTimerManager().SetTimerForNextTick(FTimerDelegate::CreateWeakLambda(this,[this](){ServerInteractWithActivity();}));
}
void AShooterPlayerController::ServerInteractWithActivity_Implementation()
{
	if (!HasAuthority() || bRegionTravelPending) { return; }
	AShooterCharacter* ShooterPawn=Cast<AShooterCharacter>(GetPawn());AFGActivityObjective* Target=nullptr;
	if (AFGRegionalActivity* Site=AFGRegionalActivity::FindFocus(ShooterPawn,Target)) { Site->Interact(ShooterPawn,Target); }
}

void AShooterPlayerController::ClickWorldMap()
{
	if (bWeaponTuningPanelOpen)
	{
		if (auto* HUD = Cast<AShooterFeedbackHUD>(GetHUD())) { HUD->SelectWeaponTuningAtCursor(); }
		return;
	}
	if (bPartyPanelOpen) { if (AFGWorldHUD* HUD=Cast<AFGWorldHUD>(GetHUD())) { HUD->SelectPartyAtCursor(); }return; }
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
	RestoreArrivalWhenReady();
	Super::PlayerTick(DeltaSeconds);
	if (IsLocalPlayerController())
	{
		AShooterCharacter* ShooterPawn=Cast<AShooterCharacter>(GetPawn());
		if (bWeaponTuningPanelOpen && (!ShooterPawn || ShooterPawn != TuningPawn.Get() || ShooterPawn->IsDead()
			|| !WeaponBeingTuned.IsValid() || ShooterPawn->GetCurrentWeapon() != WeaponBeingTuned.Get()))
		{
			CloseWeaponTuningPanel();
		}
		const bool Changed=ShooterPawn!=LocalObservedPawn.Get();
		if (Changed)
		{
			if (auto* Old=LocalObservedPawn.Get()) { Old->OnDamaged.RemoveDynamic(this,&AShooterPlayerController::OnPawnDamaged);Old->OnBulletCountUpdated.RemoveDynamic(this,&AShooterPlayerController::OnBulletCountUpdated); }
			LocalObservedPawn=ShooterPawn;
			if (ShooterPawn) { ShooterPawn->OnDamaged.AddUniqueDynamic(this,&AShooterPlayerController::OnPawnDamaged);ShooterPawn->OnBulletCountUpdated.AddUniqueDynamic(this,&AShooterPlayerController::OnBulletCountUpdated); }
		}
		if (ShooterPawn && (Changed || LocalObservedHealthUI.Get()!=BulletCounterUI))
		{
			LocalObservedHealthUI=BulletCounterUI;
			LastLifePercent=FMath::Clamp(ShooterPawn->GetCurrentHealth()/FMath::Max(ShooterPawn->GetMaxHealth(),1.0f),0.0f,1.0f);
			if (BulletCounterUI) { BulletCounterUI->UpdateHealthOnly(LastLifePercent); }
			if (auto* Gun=ShooterPawn->GetCurrentWeapon()) { OnBulletCountUpdated(Gun->GetMagazineSize(),Gun->GetBulletCount()); }
		}
	}
	if (bWorldMapOpen) { ClampMapPan(); }
	if (bDraggingMap && bWorldMapOpen)
	{
		float X=0,Y=0;
		if (GetMousePosition(X,Y)) { const FVector2D Mouse(X,Y); PanWorldMap(Mouse-LastMapMouse); LastMapMouse=Mouse; }
	}
}

void AShooterPlayerController::RestoreArrivalWhenReady()
{
	if (!HasAuthority() || !ArrivalState.IsSet()) { return; }
	AShooterCharacter* ShooterPawn=Cast<AShooterCharacter>(GetPawn());
	// During a standalone level load, possession precedes pawn BeginPlay.
	// Keep the snapshot until its loadout exists and initialization has finished.
	if (!ShooterPawn || !ShooterPawn->HasActorBegunPlay() || ShooterPawn->GetWeaponCount()!=3) { return; }
	LastLifePercent=FMath::Clamp(ArrivalState->Health/FMath::Max(ShooterPawn->GetMaxHealth(),1.0f),0.0f,1.0f);
	if (ShooterPawn->RestoreRegionState(ArrivalState.GetValue())) { ArrivalState.Reset(); }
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
	if (!bRegionTravelPending) { ClientWorldTravelFinished(bSuccess); }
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
	if (auto* Session=GetGameInstance()->GetSubsystem<UFGLocalSessionSubsystem>();Session->IsEnabled()) { Session->PartyAction(this,TEXT("invite"),Target);return; }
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
	if (auto* Session=GetGameInstance()->GetSubsystem<UFGLocalSessionSubsystem>();Session->IsEnabled()) { Session->PartyAction(this,TEXT("respond"),nullptr,bAccept);return; }
	if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->RespondToPartyInvite(this,bAccept); }
	ClientPartyInvitation(nullptr);
}
void AShooterPlayerController::ServerLeaveParty_Implementation()
{
	if (HasAuthority()) { if (auto* Session=GetGameInstance()->GetSubsystem<UFGLocalSessionSubsystem>();Session->IsEnabled()) { Session->PartyAction(this,TEXT("leave"));return; } }
	if (HasAuthority()) { if (AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld())) { D->LeaveParty(this); } }
}
void AShooterPlayerController::ClientPartyInvitation_Implementation(APlayerState* Inviter) { PendingPartyInviter=Inviter;PartyInviteName=Inviter ? Inviter->GetPlayerName() : FString(); }

void AShooterPlayerController::GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const
{
	Super::GetLifetimeReplicatedProps(OutLifetimeProps);
	DOREPLIFETIME_CONDITION(AShooterPlayerController,SessionPlayerId,COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(AShooterPlayerController,SessionPartyId,COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(AShooterPlayerController,SessionPartyLeaderId,COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(AShooterPlayerController,PartyRoster,COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(AShooterPlayerController,PartyInviteName,COND_OwnerOnly);
	DOREPLIFETIME_CONDITION(AShooterPlayerController,bRegionTravelPending,COND_OwnerOnly);
}
void AShooterPlayerController::ClientSessionNotice_Implementation(const FText& Message)
{
	SessionNotice=Message;NoticeUntil=GetWorld()->GetTimeSeconds()+4;
}

void AShooterPlayerController::TogglePartyPanel()
{
	if (!IsLocalPlayerController() || bRegionTravelPending) { return; }
	if (bPartyPanelOpen)
	{
		bPartyPanelOpen=false;if (GetPawn()) { GetPawn()->EnableInput(this); }
		SetIgnoreMoveInput(false);SetIgnoreLookInput(false);bShowMouseCursor=false;SetInputMode(FInputModeGameOnly());return;
	}
	if (bWorldMapOpen) { CloseWorldMap(); }
	CloseWeaponTuningPanel();
	bPartyPanelOpen=true;
	if (auto* ShooterPawn=Cast<AShooterCharacter>(GetPawn())) { ShooterPawn->DoStopFiring();ShooterPawn->DoStopAiming();ShooterPawn->DoStopSprinting();ShooterPawn->GetCharacterMovement()->StopMovementImmediately();ShooterPawn->DisableInput(this); }
	SetIgnoreMoveInput(true);SetIgnoreLookInput(true);bShowMouseCursor=true;
	FInputModeGameAndUI Mode;Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);Mode.SetHideCursorDuringCapture(false);SetInputMode(Mode);
}

void AShooterPlayerController::ToggleWeaponTuningPanel()
{
	if (!IsLocalPlayerController()) { return; }
	if (bWeaponTuningPanelOpen) { CloseWeaponTuningPanel(); return; }
	if (bRegionTravelPending) { return; }
	AShooterCharacter* ShooterPawn = Cast<AShooterCharacter>(GetPawn());
	if (!ShooterPawn || ShooterPawn->IsDead() || ShooterPawn->IsSwitchingWeapons() || ShooterPawn->IsHoverBikeMounted()) { return; }
	AShooterWeapon* Weapon = ShooterPawn->GetCurrentWeapon();
	AShooterFeedbackHUD* HUD = Cast<AShooterFeedbackHUD>(GetHUD());
	if (!HUD || !IsValid(Weapon) || !Weapon->GetTuningState().IsInitialized()) { return; }

	CloseWorldMap();
	if (bPartyPanelOpen) { TogglePartyPanel(); }
	bWeaponTuningPanelOpen = true;
	TuningPawn = ShooterPawn;
	WeaponBeingTuned = Weapon;
	HUD->ResetWeaponTuningControls();
	ShooterPawn->DoStopFiring();
	ShooterPawn->DoStopAiming();
	ShooterPawn->DoStopSprinting();
	ShooterPawn->GetCharacterMovement()->StopMovementImmediately();
	ShooterPawn->DisableInput(this);
	SetIgnoreMoveInput(true);
	SetIgnoreLookInput(true);
	bShowMouseCursor = true;
	if (BulletCounterUI) { BulletCounterUI->SetVisibility(ESlateVisibility::Collapsed); }
	if (MobileControlsWidget) { MobileControlsWidget->SetVisibility(ESlateVisibility::Collapsed); }
	FInputModeGameAndUI Mode;
	Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
	Mode.SetHideCursorDuringCapture(false);
	SetInputMode(Mode);
}

void AShooterPlayerController::CloseWeaponTuningPanel()
{
	if (!bWeaponTuningPanelOpen) { return; }
	bWeaponTuningPanelOpen = false;
	if (auto* ShooterPawn = TuningPawn.Get(); ShooterPawn && ShooterPawn == GetPawn()) { ShooterPawn->EnableInput(this); }
	TuningPawn.Reset();
	WeaponBeingTuned.Reset();
	SetIgnoreMoveInput(false);
	SetIgnoreLookInput(false);
	bShowMouseCursor = false;
	if (BulletCounterUI) { BulletCounterUI->SetVisibility(ESlateVisibility::Visible); }
	if (MobileControlsWidget) { MobileControlsWidget->SetVisibility(ESlateVisibility::Visible); }
	SetInputMode(FInputModeGameOnly());
}

void AShooterPlayerController::FocusPreviousTuningControl()
{
	if (auto* HUD = Cast<AShooterFeedbackHUD>(GetHUD()); bWeaponTuningPanelOpen && HUD) { HUD->MoveWeaponTuningFocus(-1); }
}

void AShooterPlayerController::FocusNextTuningControl()
{
	if (auto* HUD = Cast<AShooterFeedbackHUD>(GetHUD()); bWeaponTuningPanelOpen && HUD) { HUD->MoveWeaponTuningFocus(1); }
}

void AShooterPlayerController::ConfirmTuningControl()
{
	if (auto* HUD = Cast<AShooterFeedbackHUD>(GetHUD()); bWeaponTuningPanelOpen && HUD) { HUD->ConfirmWeaponTuningFocus(); }
}

void AShooterPlayerController::RequestWeaponTuning(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate,
	int32 PreviousExclusion)
{
	if (auto* Weapon = WeaponBeingTuned.Get(); bWeaponTuningPanelOpen && Weapon)
	{
		ServerApplyWeaponTuning(Weapon, Action, Column, Candidate, PreviousExclusion, Weapon->GetTuningState().Revision);
	}
}

void AShooterPlayerController::ServerApplyWeaponTuning_Implementation(AShooterWeapon* Weapon, EShooterWeaponTuningAction Action,
	int32 Column, int32 Candidate, int32 PreviousExclusion, int32 ExpectedRevision)
{
	if (!HasAuthority() || bRegionTravelPending || !IsValid(Weapon)) { return; }
	const AShooterCharacter* ShooterPawn = Cast<AShooterCharacter>(GetPawn());
	if (!ShooterPawn || ShooterPawn->IsDead() || ShooterPawn->IsSwitchingWeapons() || ShooterPawn->IsHoverBikeMounted()
		|| ShooterPawn->GetCurrentWeapon() != Weapon || Weapon->GetOwner() != ShooterPawn || !Weapon->GetTuningState().IsInitialized())
	{
		return;
	}
	const double Now = GetWorld()->GetTimeSeconds();
	if (Now - LastWeaponTuningRequestTime < 0.15) { return; }
	LastWeaponTuningRequestTime = Now;
	Weapon->ApplyTuning(Action, Column, Candidate, PreviousExclusion, ExpectedRevision);
}
