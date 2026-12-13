#pragma once

#include "CoreMinimal.h"
#include "ShooterWeaponTuning.generated.h"

UENUM(BlueprintType)
enum class EShooterWeaponTuningAction : uint8
{
	Roll,
	ExcludeAndRoll,
	ReplaceExclusion,
	ToggleLock
};

USTRUCT(BlueprintType)
struct FShooterWeaponTuningColumn
{
	GENERATED_BODY()

	UPROPERTY(BlueprintReadOnly, Category="Weapon Tuning")
	int32 Trait = INDEX_NONE;

	UPROPERTY(BlueprintReadOnly, Category="Weapon Tuning")
	int32 ExcludedMask = 0;
	bool IsExcluded(int32 Candidate) const;
	int32 CountCandidates() const;
};

/** Owner-only practice roll and its weapon-specific material balance. */
USTRUCT(BlueprintType)
struct FShooterWeaponTuningState
{
	GENERATED_BODY()

	static constexpr int32 ColumnCount = 2;
	static constexpr int32 CandidateCount = 5;
	static constexpr int32 InitialItems = 24;
	static constexpr int32 RollCost = 2;
	static constexpr int32 LockedRollCost = 3;
	static constexpr int32 ReplaceCost = 1;

	UPROPERTY(BlueprintReadOnly, Category="Weapon Tuning")
	TArray<FShooterWeaponTuningColumn> Columns;

	UPROPERTY(BlueprintReadOnly, Category="Weapon Tuning")
	int32 LockedColumn = INDEX_NONE;

	UPROPERTY(BlueprintReadOnly, Category="Weapon Tuning")
	int32 Items = 0;

	UPROPERTY(BlueprintReadOnly, Category="Weapon Tuning")
	int32 Revision = 0;

	bool IsInitialized() const { return Columns.Num() == ColumnCount; }
	void Initialize(const FRandomStream& Random);
	int32 GetCost(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate, int32 PreviousExclusion) const;
	bool TryApply(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate, int32 PreviousExclusion,
		int32 ExpectedRevision, const FRandomStream& Random);

private:
	void RollUnlockedColumns(const FRandomStream& Random);
};
