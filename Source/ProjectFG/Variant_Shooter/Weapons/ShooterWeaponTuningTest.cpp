#include "ShooterWeaponTuning.h"

#if WITH_DEV_AUTOMATION_TESTS
#include "Misc/AutomationTest.h"

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FShooterWeaponTuningTest, "ProjectFG.Shooter.WeaponTuning.PoolsAndCosts",
	EAutomationTestFlags::EditorContext | EAutomationTestFlags::EngineFilter)

bool FShooterWeaponTuningTest::RunTest(const FString& Parameters)
{
	using EAction = EShooterWeaponTuningAction;
	FRandomStream Random(2485);
	FShooterWeaponTuningState State;
	State.Initialize(Random);
	if (!TestEqual(TEXT("First roll creates two columns"), State.Columns.Num(), 2)) { return false; }
	for (const FShooterWeaponTuningColumn& Pool : State.Columns)
	{
		TestEqual(TEXT("Five candidates in each starting column"), Pool.CountCandidates(), 5);
		TestTrue(TEXT("Initial result is a valid candidate"), Pool.Trait >= 0 && Pool.Trait < 5);
	}
	TestEqual(TEXT("Initial practice material balance"), State.Items, 24);

	const int32 Removed = State.Columns[0].Trait;
	const int32 BeforeExclude = State.Revision;
	TestTrue(TEXT("Current trait can be excluded and rerolled"), State.TryApply(EAction::ExcludeAndRoll, 0, Removed, INDEX_NONE, BeforeExclude, Random));
	TestEqual(TEXT("Exclusion takes one candidate from the selected column"), State.Columns[0].CountCandidates(), 4);
	TestEqual(TEXT("Other column still has five candidates"), State.Columns[1].CountCandidates(), 5);
	TestTrue(TEXT("Reroll never selects the excluded current trait"), State.Columns[0].IsExcluded(Removed) && State.Columns[0].Trait != Removed);
	TestEqual(TEXT("Normal reroll costs two items"), State.Items, 22);
	TestFalse(TEXT("Submitting an already processed revision is rejected"), State.TryApply(EAction::Roll, INDEX_NONE, INDEX_NONE, INDEX_NONE, BeforeExclude, Random));
	TestEqual(TEXT("Rejected duplicate does not charge again"), State.Items, 22);

	const int32 RightTrait = State.Columns[1].Trait;
	TestTrue(TEXT("Right current trait can be locked"), State.TryApply(EAction::ToggleLock, 1, INDEX_NONE, INDEX_NONE, State.Revision, Random));
	TestEqual(TEXT("Toggling lock is free"), State.Items, 22);
	TestFalse(TEXT("Cannot change the locked column's pool"), State.TryApply(EAction::ExcludeAndRoll, 1, RightTrait, INDEX_NONE, State.Revision, Random));
	TestTrue(TEXT("The other column can roll with the lock applied"), State.TryApply(EAction::Roll, INDEX_NONE, INDEX_NONE, INDEX_NONE, State.Revision, Random));
	TestEqual(TEXT("Locked right trait stays selected"), State.Columns[1].Trait, RightTrait);
	TestEqual(TEXT("Locked roll costs three items"), State.Items, 19);

	const int32 Alternative = State.Columns[0].Trait;
	TestTrue(TEXT("Choose a different exclusion without changing the current roll"), State.TryApply(EAction::ReplaceExclusion, 0, Alternative, Removed, State.Revision, Random));
	TestEqual(TEXT("Replacement costs one item even though the other line is locked"), State.Items, 18);
	TestTrue(TEXT("Old candidate returns and the replacement is excluded"), !State.Columns[0].IsExcluded(Removed) && State.Columns[0].IsExcluded(Alternative));
	TestEqual(TEXT("Replacement keeps the pool size"), State.Columns[0].CountCandidates(), 4);
	TestEqual(TEXT("Replacement does not spend a second roll"), State.Columns[0].Trait, Alternative);
	TestTrue(TEXT("A later roll uses the updated pool"), State.TryApply(EAction::Roll, INDEX_NONE, INDEX_NONE, INDEX_NONE, State.Revision, Random));
	TestFalse(TEXT("New exclusion is not rolled"), State.Columns[0].IsExcluded(State.Columns[0].Trait));
	TestTrue(TEXT("Lock can be undone"), State.TryApply(EAction::ToggleLock, 1, INDEX_NONE, INDEX_NONE, State.Revision, Random));

	for (int32 Candidate = 0; Candidate < 5 && State.Columns[0].CountCandidates() > 1; ++Candidate)
	{
		if (!State.Columns[0].IsExcluded(Candidate))
		{
			TestTrue(TEXT("Can narrow an unlocked pool to one candidate"), State.TryApply(EAction::ExcludeAndRoll, 0, Candidate, INDEX_NONE, State.Revision, Random));
		}
	}
	const int32 Balance = State.Items;
	TestEqual(TEXT("Narrowing retains one possible result"), State.Columns[0].CountCandidates(), 1);
	TestFalse(TEXT("Cannot exclude the last available candidate"), State.TryApply(EAction::ExcludeAndRoll, 0, State.Columns[0].Trait, INDEX_NONE, State.Revision, Random));
	TestFalse(TEXT("Out-of-range column is rejected"), State.TryApply(EAction::ToggleLock, -2, 0, INDEX_NONE, State.Revision, Random));
	TestFalse(TEXT("Out-of-range candidate is rejected"), State.TryApply(EAction::ReplaceExclusion, 0, 5, 0, State.Revision, Random));
	TestEqual(TEXT("Invalid actions do not spend items"), State.Items, Balance);

	for (int32 Roll = 0; Roll < Balance / 2; ++Roll)
	{
		TestTrue(TEXT("Funded reroll applies"), State.TryApply(EAction::Roll, INDEX_NONE, INDEX_NONE, INDEX_NONE, State.Revision, Random));
	}
	const int32 FinalRevision = State.Revision;
	TestFalse(TEXT("Insufficient materials reject the roll"), State.TryApply(EAction::Roll, INDEX_NONE, INDEX_NONE, INDEX_NONE, FinalRevision, Random));
	TestEqual(TEXT("Failed spend leaves the revision intact"), State.Revision, FinalRevision);
	return true;
}
#endif
