#include "ShooterWeaponTuning.h"

namespace
{
	bool IsTuningCandidate(int32 Candidate)
	{
		return Candidate >= 0 && Candidate < FShooterWeaponTuningState::CandidateCount;
	}
}

bool FShooterWeaponTuningColumn::IsExcluded(int32 Candidate) const
{
	return IsTuningCandidate(Candidate) && (ExcludedMask & (1 << Candidate)) != 0;
}

int32 FShooterWeaponTuningColumn::CountCandidates() const
{
	int32 Count = 0;
	for (int32 Candidate = 0; Candidate < FShooterWeaponTuningState::CandidateCount; ++Candidate)
	{
		Count += IsExcluded(Candidate) ? 0 : 1;
	}
	return Count;
}

void FShooterWeaponTuningState::Initialize(const FRandomStream& Random)
{
	if (IsInitialized()) { return; }
	Columns.SetNum(ColumnCount);
	Items = InitialItems;
	Revision = 1;
	RollUnlockedColumns(Random);
}

int32 FShooterWeaponTuningState::GetCost(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate,
	int32 PreviousExclusion) const
{
	if (!IsInitialized()) { return INDEX_NONE; }
	const int32 Cost = LockedColumn == INDEX_NONE ? RollCost : LockedRollCost;
	if (Action == EShooterWeaponTuningAction::Roll) { return Cost; }
	if (!Columns.IsValidIndex(Column)) { return INDEX_NONE; }
	if (Action == EShooterWeaponTuningAction::ToggleLock) { return 0; }
	if (Column == LockedColumn || !IsTuningCandidate(Candidate) || Columns[Column].IsExcluded(Candidate))
	{
		return INDEX_NONE;
	}

	const FShooterWeaponTuningColumn& Pool = Columns[Column];
	if (Action == EShooterWeaponTuningAction::ExcludeAndRoll && Pool.CountCandidates() > 1) { return Cost; }
	if (Action == EShooterWeaponTuningAction::ReplaceExclusion && Pool.IsExcluded(PreviousExclusion))
	{
		return ReplaceCost;
	}
	return INDEX_NONE;
}

bool FShooterWeaponTuningState::TryApply(EShooterWeaponTuningAction Action, int32 Column, int32 Candidate,
	int32 PreviousExclusion, int32 ExpectedRevision, const FRandomStream& Random)
{
	if (ExpectedRevision != Revision) { return false; }
	const int32 Cost = GetCost(Action, Column, Candidate, PreviousExclusion);
	if (Cost == INDEX_NONE || Cost > Items) { return false; }

	switch (Action)
	{
	case EShooterWeaponTuningAction::ToggleLock:
		LockedColumn = LockedColumn == Column ? INDEX_NONE : Column;
		break;
	case EShooterWeaponTuningAction::ReplaceExclusion:
		Columns[Column].ExcludedMask &= ~(1 << PreviousExclusion);
		Columns[Column].ExcludedMask |= 1 << Candidate;
		break;
	case EShooterWeaponTuningAction::ExcludeAndRoll:
		Columns[Column].ExcludedMask |= 1 << Candidate;
		RollUnlockedColumns(Random);
		break;
	case EShooterWeaponTuningAction::Roll:
		RollUnlockedColumns(Random);
		break;
	default:
		return false;
	}

	Items -= Cost;
	++Revision;
	return true;
}

void FShooterWeaponTuningState::RollUnlockedColumns(const FRandomStream& Random)
{
	for (int32 Column = 0; Column < Columns.Num(); ++Column)
	{
		if (Column == LockedColumn) { continue; }
		FShooterWeaponTuningColumn& Pool = Columns[Column];
		int32 Pick = Random.RandRange(0, Pool.CountCandidates() - 1);
		for (int32 Candidate = 0; Candidate < CandidateCount; ++Candidate)
		{
			if (!Pool.IsExcluded(Candidate) && Pick-- == 0)
			{
				Pool.Trait = Candidate;
				break;
			}
		}
	}
}
