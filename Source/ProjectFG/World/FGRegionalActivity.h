#pragma once
#include "CoreMinimal.h"
#include "GameFramework/Actor.h"
#include "FGRegionalActivity.generated.h"

class AShooterCharacter;
class AShooterNPC;
class AFGActivityObjective;

UENUM(BlueprintType)
enum class EFGActivityKind : uint8 { Recovery, Relay, Growth, Signal, Hunt, Sweep };
UENUM(BlueprintType)
enum class EFGActivityState : uint8 { Ready, Combat, Objectives, Counterattack, Completed, Failed };

/** Server-owned, phase-specific field encounter. Public sites use the regional clock. */
UCLASS()
class PROJECTFG_API AFGRegionalActivity : public AActor
{
	GENERATED_BODY()
public:
	AFGRegionalActivity();
	UPROPERTY(Replicated, BlueprintReadOnly) int32 ZoneIndex=INDEX_NONE;
	UPROPERTY(Replicated, BlueprintReadOnly) int32 PhaseIndex=0;
	UPROPERTY(Replicated, BlueprintReadOnly) bool bPublic=false;
	UPROPERTY(Replicated, BlueprintReadOnly) EFGActivityKind Kind=EFGActivityKind::Recovery;
	UPROPERTY(Replicated, BlueprintReadOnly) EFGActivityState State=EFGActivityState::Ready;
	UPROPERTY(Replicated, BlueprintReadOnly) int32 Sequence=INDEX_NONE;
	UPROPERTY(Replicated, BlueprintReadOnly) int32 CompletedObjectives=0;
	UPROPERTY(Replicated, BlueprintReadOnly) int32 LivingEnemies=0;
	UPROPERTY(Replicated, BlueprintReadOnly) float Progress=0;
	UPROPERTY(Replicated, BlueprintReadOnly) float Deadline=0;
	UPROPERTY(Replicated, BlueprintReadOnly) float NextAvailableTime=0;
	UPROPERTY(Replicated, BlueprintReadOnly) FString FailureReason;
	UPROPERTY(Replicated, BlueprintReadOnly) TArray<TObjectPtr<AFGActivityObjective>> Objectives;
	UPROPERTY(VisibleAnywhere) TObjectPtr<class UStaticMeshComponent> Beacon;
	UPROPERTY(EditAnywhere) TSubclassOf<AShooterNPC> NPCClass;
	UPROPERTY(EditAnywhere) float ActivitySeconds=150;
	UPROPERTY(EditAnywhere) float ChannelSeconds=3;
	UPROPERTY(EditAnywhere) float SignalSeconds=25;
	UPROPERTY(EditAnywhere) float AbandonSeconds=15;
	UPROPERTY(EditAnywhere) float FailureCooldown=20;
	UFUNCTION(BlueprintPure) FString GetTitle() const;
	static FString GetKindTitle(EFGActivityKind ActivityKind);
	UFUNCTION(BlueprintPure) FString GetObjectiveText() const;
	UFUNCTION(BlueprintPure) bool IsRunning() const;
	UFUNCTION(BlueprintPure) bool IsAvailable() const;
	UFUNCTION(BlueprintPure) bool IsParticipant(const AShooterCharacter* Player) const;
	UFUNCTION(BlueprintPure) float GetServerTime() const;
	UFUNCTION(BlueprintCallable) bool Interact(AShooterCharacter* Player, AFGActivityObjective* Objective);
	bool CanUse(const AShooterCharacter* Player,const AActor* Target) const;
	void ObjectiveDestroyed(AFGActivityObjective* Objective);
	static AFGRegionalActivity* FindFocus(AShooterCharacter* Player,AFGActivityObjective*& OutObjective);
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(EEndPlayReason::Type Reason) override;
private:
	UPROPERTY() TArray<TObjectPtr<AShooterNPC>> Enemies;
	UPROPERTY() TObjectPtr<AFGActivityObjective> ChannelTarget;
	float AbsentSince=-1;
	int32 SpawnedInWave=0;
	bool bRegistered=false;
	bool Start();
	bool SpawnWave(bool bFinal);
	bool SpawnObjectives();
	void Finish(bool bSuccess,const FString& Reason=FString());
	void ClearEncounter();
	bool FindGround(const FVector& Desired,FVector& Out,bool bRequireStandingPad=false) const;
};

/** Interactable cache/relay or shootable growth. Ownership carries zone/phase. */
UCLASS()
class PROJECTFG_API AFGActivityObjective : public AActor
{
	GENERATED_BODY()
public:
	AFGActivityObjective();
	UPROPERTY(Replicated, BlueprintReadOnly) bool bResolved=false;
	UPROPERTY(Replicated, BlueprintReadOnly) float Health=120;
	UPROPERTY(Replicated, BlueprintReadOnly) int32 Index=0;
	UPROPERTY(VisibleAnywhere) TObjectPtr<class UStaticMeshComponent> Shape;
	virtual float TakeDamage(float Damage,const FDamageEvent& Event,AController* Source,AActor* Causer) override;
	virtual bool IsNetRelevantFor(const AActor* Viewer,const AActor* Target,const FVector& Location) const override;
	virtual void Tick(float DeltaSeconds) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& OutLifetimeProps) const override;
protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(EEndPlayReason::Type Reason) override;
private:
	bool bRegistered=false;
};
