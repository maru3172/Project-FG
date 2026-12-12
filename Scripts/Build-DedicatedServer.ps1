param([string]$EngineRoot)
$ErrorActionPreference = 'Stop'
$EngineRoot = & (Join-Path $PSScriptRoot 'Resolve-Engine.ps1') -EngineRoot $EngineRoot
if (Test-Path -LiteralPath (Join-Path $EngineRoot 'Engine/Build/InstalledBuild.txt')) {
    Write-Warning 'Installed builds require explicit Win64 Server support. Use a source build or a server-enabled custom installed build if this engine rejects the target.'
}
$dedicatedProject = Join-Path (Split-Path $PSScriptRoot -Parent) 'ProjectFG.uproject'
& (Join-Path $EngineRoot 'Engine/Build/BatchFiles/Build.bat') ProjectFGServer Win64 Development "-Project=$dedicatedProject" -WaitMutex -NoHotReloadFromIDE
if ($LASTEXITCODE -ne 0) { throw 'Server target compilation failed. See UnrealBuildTool output.' }
