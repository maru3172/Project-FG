using UnrealBuildTool;

public class ProjectFGServerTarget : TargetRules
{
	public ProjectFGServerTarget(TargetInfo Target) : base(Target)
	{
		Type = TargetType.Server;
		DefaultBuildSettings = BuildSettingsVersion.Latest;
		IncludeOrderVersion = EngineIncludeOrderVersion.Latest;
		ExtraModuleNames.Add("ProjectFG");
	}
}
