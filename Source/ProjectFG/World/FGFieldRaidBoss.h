#pragma once
#include "CoreMinimal.h"
#include "ShooterNPC.h"
#include "FGFieldRaidBoss.generated.h"

class AFGFieldRaidSite;
class AShooterCharacter;
class UDecalComponent;
class UMaterialInterface;
class UMaterialInstanceDynamic;
class UAnimSequence;
class UStaticMeshComponent;
class USoundBase;
class USoundAttenuation;

UENUM(BlueprintType)
enum class EFGRaidStage : uint8 { Dormant, Pursuit, Windup, Active, Recovery, Disabled, Defeated };
UENUM(BlueprintType)
enum class EFGRaidAttack : uint8 { Slam, Charge, Wave, Storm, Bombardment, Roots };

USTRUCT(BlueprintType)
struct FFGRaidCombat
{
	GENERATED_BODY()
	UPROPERTY(BlueprintReadOnly) EFGRaidStage Stage=EFGRaidStage::Dormant;
	UPROPERTY(BlueprintReadOnly) EFGRaidAttack Attack=EFGRaidAttack::Slam;
	UPROPERTY(BlueprintReadOnly) FVector Origin=FVector::ZeroVector;
	UPROPERTY(BlueprintReadOnly) FVector Direction=FVector::ForwardVector;
	UPROPERTY(BlueprintReadOnly) TArray<FVector> ImpactPoints;
	UPROPERTY(BlueprintReadOnly) TObjectPtr<AShooterCharacter> Target;
	UPROPERTY(BlueprintReadOnly) float StartTime=0;
	UPROPERTY(BlueprintReadOnly) float Windup=1.2f;
	UPROPERTY(BlueprintReadOnly) float ActiveSeconds=.2f;
	UPROPERTY(BlueprintReadOnly) float Recovery=2;
	UPROPERTY(BlueprintReadOnly) float Radius=1100;
	UPROPERTY(BlueprintReadOnly) int32 Serial=0;
};

/** Readable, authority-driven raid attacks. All patterns remain solo-solvable. */
UCLASS()
class PROJECTFG_API AFGFieldRaidBoss : public AShooterNPC
{
	GENERATED_BODY()
public:
	AFGFieldRaidBoss();
	virtual void Tick(float DeltaSeconds) override;
	virtual float TakeDamage(float Damage,const FDamageEvent& Event,AController* EventInstigator,AActor* Causer) override;
	virtual void GetLifetimeReplicatedProps(TArray<FLifetimeProperty>& Out) const override;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") TObjectPtr<AFGFieldRaidSite> Site;
	UPROPERTY(EditAnywhere,Replicated,BlueprintReadOnly,Category="Raid") int32 Archetype=0;
	UPROPERTY(ReplicatedUsing=OnRep_Combat,BlueprintReadOnly,Category="Raid") FFGRaidCombat Combat;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") int32 CounteredPatterns=0;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") int32 AttackCount=0;
	UPROPERTY(Replicated,BlueprintReadOnly,Category="Raid") int32 DamagingHits=0;
	UPROPERTY(EditDefaultsOnly,Category="Raid|Presentation") TObjectPtr<UMaterialInterface> WarningMaterial;
	UPROPERTY(EditDefaultsOnly,Category="Raid|Presentation") TObjectPtr<UAnimSequence> IdleAnimation;
	UPROPERTY(EditDefaultsOnly,Category="Raid|Presentation") TObjectPtr<UAnimSequence> WalkAnimation;
	UPROPERTY(EditDefaultsOnly,Category="Raid|Presentation") TObjectPtr<UAnimSequence> AttackAnimation;
	UPROPERTY(EditDefaultsOnly,Category="Raid|Presentation") TObjectPtr<USoundBase> TelegraphSound;
	UPROPERTY(EditDefaultsOnly,Category="Raid|Presentation") TObjectPtr<USoundBase> ImpactSound;
	UPROPERTY(EditDefaultsOnly,Category="Raid|Presentation") TObjectPtr<USoundAttenuation> SoundAttenuation;
	UPROPERTY(VisibleAnywhere,BlueprintReadOnly) TArray<TObjectPtr<UDecalComponent>> WarningDecals;
	UPROPERTY(VisibleAnywhere,BlueprintReadOnly) TArray<TObjectPtr<UStaticMeshComponent>> ArmorPieces;
	UFUNCTION(BlueprintPure,Category="Raid") bool IsEnraged() const { return GetHealthFraction()<=.45f; }
	UFUNCTION(BlueprintPure,Category="Raid") FText GetAttackCue() const;
	UFUNCTION(BlueprintPure,Category="Raid") float GetTelegraphProgress() const;
	void DisableFromPattern(float Duration);
protected:
	virtual void BeginPlay() override;
private:
	UFUNCTION() void OnRep_Combat();
	void SetStage(EFGRaidStage Stage,float Duration);
	void BeginAttack(AShooterCharacter* Target);
	void UpdateAuthority(float DeltaSeconds);
	void UpdatePresentation();
	void ApplyAttack(float PreviousAge,float Age);
	bool HasSightTo(const AShooterCharacter* Player) const;
	FVector GroundAt(FVector Position) const;
	float Now() const;
	float StageUntil=0;
	float LastActiveAge=0;
	float NextMoveTime=0;
	int32 VisualSerial=-1;
	EFGRaidStage VisualStage=EFGRaidStage::Defeated;
	TSet<TWeakObjectPtr<AShooterCharacter>> HitPlayers;
	UPROPERTY() TArray<TObjectPtr<UMaterialInstanceDynamic>> WarningInstances;
	UPROPERTY() TObjectPtr<UMaterialInstanceDynamic> CoreMaterial;
};
