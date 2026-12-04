param([Parameter(Mandatory=$true)][string]$EngineRoot)
$ErrorActionPreference = 'Stop'
if (Test-Path -LiteralPath (Join-Path $EngineRoot 'Engine/Build/InstalledBuild.txt')) {
    Write-Warning 'Installed builds require explicit Win64 Server support. The current Epic Launcher UE_5.8 distribution rejected this target; use a source build or a server-enabled custom installed build.'
}
$dedicatedProject = Join-Path (Split-Path $PSScriptRoot -Parent) 'ProjectFG.uproject'
& (Join-Path $EngineRoot 'Engine/Build/BatchFiles/Build.bat') ProjectFGServer Win64 Development "-Project=$dedicatedProject" -WaitMutex -NoHotReloadFromIDE
if ($LASTEXITCODE -ne 0) { throw 'Server target compilation failed. See UnrealBuildTool output.' }
