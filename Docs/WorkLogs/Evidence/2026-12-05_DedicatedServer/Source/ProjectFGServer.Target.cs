using UnrealBuildTool;

public class ProjectFGServerTarget : TargetRules
{
	public ProjectFGServerTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Server;
		DefaultBuildSettings = BuildSettingsVersion.V7;
		IncludeOrderVersion = EngineIncludeOrderVersion.Unreal5_8;
		ExtraModuleNames.Add("ProjectFG");
	}
}
