#include "World/FGLocalSessionSubsystem.h"
#include "World/FGWorldDirector.h"
#include "ShooterPlayerController.h"
#include "ShooterCharacter.h"
#include "ShooterWeapon.h"
#include "GameFramework/PlayerState.h"
#include "HttpModule.h"
#include "Interfaces/IHttpRequest.h"
#include "Interfaces/IHttpResponse.h"
#include "Dom/JsonObject.h"
#include "Serialization/JsonSerializer.h"
#include "Serialization/JsonWriter.h"
#include "Engine/World.h"
#include "Engine/GameInstance.h"
#include "TimerManager.h"

namespace
{
	FString Id(const FGuid& Guid) { return Guid.ToString(EGuidFormats::DigitsWithHyphensLower); }
	TArray<TSharedPtr<FJsonValue>> Numbers(const TArray<int32>& Values)
	{
		TArray<TSharedPtr<FJsonValue>> Result;for (int32 V:Values) { Result.Add(MakeShared<FJsonValueNumber>(V)); }return Result;
	}
}
UWorld* UFGLocalSessionSubsystem::GetWorld() const { return GetGameInstance() ? GetGameInstance()->GetWorld() : nullptr; }
bool UFGLocalSessionSubsystem::IsEnabled() const
{
	int32 Port=0;const FString Text=FPlatformMisc::GetEnvironmentVariable(TEXT("FG_LOCAL_SESSION_PORT"));
	return LexTryParseString(Port,*Text) && Port>=1024 && Port<=65535 && !FPlatformMisc::GetEnvironmentVariable(TEXT("FG_LOCAL_SESSION_KEY")).IsEmpty();
}
void UFGLocalSessionSubsystem::Post(const FString& Path,TSharedRef<FJsonObject> Body,TFunction<void(bool,TSharedPtr<FJsonObject>)> Complete)
{
	if (!IsEnabled()) { Complete(false,nullptr);return; }
	Body->SetStringField(TEXT("server_id"),Id(ServerId));
	FString Json;auto Writer=TJsonWriterFactory<>::Create(&Json);FJsonSerializer::Serialize(Body,Writer);
	auto Request=FHttpModule::Get().CreateRequest();
	Request->SetURL(TEXT("http://127.0.0.1:")+FPlatformMisc::GetEnvironmentVariable(TEXT("FG_LOCAL_SESSION_PORT"))+Path);
	Request->SetVerb(TEXT("POST"));Request->SetHeader(TEXT("Content-Type"),TEXT("application/json"));
	Request->SetHeader(TEXT("X-FG-Server-Key"),FPlatformMisc::GetEnvironmentVariable(TEXT("FG_LOCAL_SESSION_KEY")));
	Request->SetContentAsString(Json);Request->SetTimeout(3);
	TWeakObjectPtr<UFGLocalSessionSubsystem> Weak(this);
	Request->OnProcessRequestComplete().BindLambda([Weak,Done=MoveTemp(Complete)](FHttpRequestPtr,FHttpResponsePtr Response,bool Success) mutable
	{
		if (!Weak.IsValid()) { return; }TSharedPtr<FJsonObject> Data;
		const bool Ok=Success && Response.IsValid() && Response->GetResponseCode()==200 && FJsonSerializer::Deserialize(TJsonReaderFactory<>::Create(Response->GetContentAsString()),Data);
		Done(Ok,Data);
	});
	if (!Request->ProcessRequest()) { Request->OnProcessRequestComplete().ExecuteIfBound(Request,nullptr,false); }
}
void UFGLocalSessionSubsystem::ApplyParty(AShooterPlayerController* Player,const TSharedPtr<FJsonObject>& Data)
{
	if (!IsValid(Player) || !Player->HasAuthority() || !Data) { return; }
	FGuid::Parse(Data->GetStringField(TEXT("party_id")),Player->SessionPartyId);
	if (Data->GetStringField(TEXT("party_id")).IsEmpty()) { Player->SessionPartyId.Invalidate(); }
	FGuid::Parse(Data->GetStringField(TEXT("leader_id")),Player->SessionPartyLeaderId);
	if (Data->GetStringField(TEXT("leader_id")).IsEmpty()) { Player->SessionPartyLeaderId.Invalidate(); }
	Player->PartyInviteName=Data->GetStringField(TEXT("inviter_name"));Player->PartyRoster.Reset();
	for (const auto& Item:Data->GetArrayField(TEXT("roster")))
	{
		const auto& Entry=Item->AsObject();auto& Row=Player->PartyRoster.AddDefaulted_GetRef();
		FGuid::Parse(Entry->GetStringField(TEXT("player_id")),Row.PlayerId);Row.DisplayName=Entry->GetStringField(TEXT("name"));Row.RegionIndex=int32(Entry->GetNumberField(TEXT("region")));
	}
	Player->ForceNetUpdate();
}
void UFGLocalSessionSubsystem::Tick(float DeltaSeconds)
{
	const UWorld* W=GetWorld();AFGWorldDirector* D=AFGWorldDirector::Find(W);
	if (!D || !D->HasAuthority() || !D->Regions.IsValidIndex(D->ActiveRegionIndex) || !IsEnabled() || bPolling || FPlatformTime::Seconds()<NextPoll) { return; }
	NextPoll=FPlatformTime::Seconds()+.75;bPolling=true;
	auto Body=MakeShared<FJsonObject>();Body->SetNumberField(TEXT("region"),D->ActiveRegionIndex);TArray<TSharedPtr<FJsonValue>> Players;
	for (auto It=W->GetPlayerControllerIterator();It;++It)
	{
		AShooterPlayerController* PC=Cast<AShooterPlayerController>(It->Get());if (!PC || !PC->PlayerState || !PC->SessionPlayerId.IsValid()) { continue; }
		auto Entry=MakeShared<FJsonObject>();Entry->SetStringField(TEXT("player_id"),Id(PC->SessionPlayerId));Entry->SetStringField(TEXT("name"),PC->PlayerState->GetPlayerName());Players.Add(MakeShared<FJsonValueObject>(Entry));
	}
	Body->SetArrayField(TEXT("players"),Players);
	Post(TEXT("/presence"),Body,[this](bool Ok,TSharedPtr<FJsonObject> Data)
	{
		bPolling=false;if (!Ok || !GetWorld()) { return; }
		for (const auto& Item:Data->GetArrayField(TEXT("players")))
		{
			const auto& Entry=Item->AsObject();FGuid PlayerId;FGuid::Parse(Entry->GetStringField(TEXT("player_id")),PlayerId);
			for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It) { if (auto* PC=Cast<AShooterPlayerController>(It->Get());PC && PC->SessionPlayerId==PlayerId) { ApplyParty(PC,Entry);break; } }
		}
	});
}
void UFGLocalSessionSubsystem::PartyAction(AShooterPlayerController* PC,const FString& Action,APlayerState* Target,bool Accept)
{
	if (!PC || !PC->HasAuthority()) { return; }AFGWorldDirector* D=AFGWorldDirector::Find(GetWorld());if (!D) { return; }
	auto Body=MakeShared<FJsonObject>();Body->SetStringField(TEXT("player_id"),Id(PC->SessionPlayerId));Body->SetNumberField(TEXT("capacity"),D->MaxPlayersPerPhase);Body->SetBoolField(TEXT("accept"),Accept);
	if (Action==TEXT("invite"))
	{
		AShooterPlayerController* To=nullptr;for (auto It=GetWorld()->GetPlayerControllerIterator();It;++It) { if ((*It)->PlayerState==Target) { To=Cast<AShooterPlayerController>(It->Get());break; } }
		if (!To || To==PC) { return; }Body->SetStringField(TEXT("target_id"),Id(To->SessionPlayerId));
	}
	TWeakObjectPtr<AShooterPlayerController> Weak(PC);
	Post(TEXT("/party/")+Action,Body,[this,Weak](bool Ok,TSharedPtr<FJsonObject>)
	{
		PollSoon();if (Weak.IsValid() && !Ok) { Weak->ClientSessionNotice(FText::FromString(TEXT("파티 요청을 처리하지 못했습니다."))); }
	});
}
bool UFGLocalSessionSubsystem::BeginTravel(AShooterPlayerController* PC,int32 Region,int32 Zone,const FString& Endpoint)
{
	AShooterCharacter* Pawn=PC ? Cast<AShooterCharacter>(PC->GetPawn()) : nullptr;
	if (!IsEnabled() || !Pawn || PC->bRegionTravelPending || !PC->HasAuthority()) { return false; }
	FFGRegionTravelState State;if (!Pawn->CaptureRegionState(State)) { return false; }
	Pawn->DoStopFiring();Pawn->DoStopAiming();Pawn->DoStopSprinting();Pawn->GetCurrentWeapon()->CancelReload();PC->bRegionTravelPending=true;PC->ForceNetUpdate();
	auto Body=MakeShared<FJsonObject>();Body->SetStringField(TEXT("player_id"),Id(PC->SessionPlayerId));Body->SetNumberField(TEXT("destination_region"),Region);Body->SetNumberField(TEXT("zone"),Zone);
	auto Snapshot=MakeShared<FJsonObject>();Snapshot->SetNumberField(TEXT("health"),State.Health);Snapshot->SetNumberField(TEXT("recovery_delay"),State.RecoveryDelay);Snapshot->SetNumberField(TEXT("slot"),State.Slot);Snapshot->SetArrayField(TEXT("ammo"),Numbers(State.Ammo));Snapshot->SetArrayField(TEXT("profiles"),Numbers(State.Profiles));Body->SetObjectField(TEXT("state"),Snapshot);
	TWeakObjectPtr<AShooterPlayerController> Weak(PC);
	Post(TEXT("/travel/issue"),Body,[Weak,Endpoint,Zone](bool Ok,TSharedPtr<FJsonObject> Data)
	{
		if (!Weak.IsValid()) { return; }AShooterPlayerController* Player=Weak.Get();
		if (!Ok) { Player->bRegionTravelPending=false;Player->ForceNetUpdate();Player->CompleteRegionTravelPreparation(false);Player->ClientSessionNotice(FText::FromString(TEXT("지역 이동을 준비하지 못했습니다. 잠시 후 다시 시도해 주세요.")));return; }
		const FString URL=Endpoint+FString::Printf(TEXT("?FGZone=%d?FGTransfer="),Zone)+Data->GetStringField(TEXT("ticket"));
		Player->CompleteRegionTravelPreparation(true);Player->ClientTravel(URL,TRAVEL_Absolute);
	});return true;
}
void UFGLocalSessionSubsystem::Claim(const FString& Ticket,int32 Region,int32 Zone,TFunction<void(bool,FFGRegionTravelState,TSharedPtr<FJsonObject>)> Complete)
{
	auto Body=MakeShared<FJsonObject>();Body->SetStringField(TEXT("ticket"),Ticket);Body->SetNumberField(TEXT("region"),Region);Body->SetNumberField(TEXT("zone"),Zone);
	Post(TEXT("/travel/claim"),Body,[Done=MoveTemp(Complete)](bool Ok,TSharedPtr<FJsonObject> Data) mutable
	{
		FFGRegionTravelState State;
		if (Ok)
		{
			FGuid::Parse(Data->GetStringField(TEXT("player_id")),State.PlayerId);const auto& S=Data->GetObjectField(TEXT("state"));
			State.Health=S->GetNumberField(TEXT("health"));State.RecoveryDelay=S->GetNumberField(TEXT("recovery_delay"));State.Slot=S->GetNumberField(TEXT("slot"));
			for (const auto& V:S->GetArrayField(TEXT("ammo"))) { State.Ammo.Add(int32(V->AsNumber())); }
			for (const auto& V:S->GetArrayField(TEXT("profiles"))) { State.Profiles.Add(int32(V->AsNumber())); }
		}Done(Ok,State,Data);
	});
}
