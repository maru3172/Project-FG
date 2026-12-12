param([string]$EngineRoot, [switch]$Python)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$engineProject = Join-Path (Split-Path $PSScriptRoot -Parent) 'ProjectFG.uproject'
$engineAssociation = (Get-Content -LiteralPath $engineProject -Raw | ConvertFrom-Json).EngineAssociation
if (-not $engineAssociation) { throw 'ProjectFG.uproject has no EngineAssociation.' }
if (-not $EngineRoot) {
    $engineCandidates = @()
    $engineRegistryKey = "HKLM:\SOFTWARE\EpicGames\Unreal Engine\$engineAssociation"
    if (Test-Path -LiteralPath $engineRegistryKey) {
        $engineCandidates += (Get-ItemProperty -LiteralPath $engineRegistryKey).InstalledDirectory
    }
    $engineBuildsKey = 'HKCU:\Software\Epic Games\Unreal Engine\Builds'
    if (Test-Path -LiteralPath $engineBuildsKey) {
        $engineCandidates += (Get-ItemProperty -LiteralPath $engineBuildsKey).PSObject.Properties[$engineAssociation].Value
    }
    $engineCandidates += Join-Path $env:ProgramFiles "Epic Games/UE_$engineAssociation"
    $EngineRoot = $engineCandidates | Where-Object { $_ -and (Test-Path -LiteralPath (Join-Path $_ 'Engine/Build/Build.version')) } | Select-Object -First 1
    if (-not $EngineRoot) { throw "Cannot locate engine '$engineAssociation'. Supply -EngineRoot for this installation." }
}
$engineVersionPath = Join-Path $EngineRoot 'Engine/Build/Build.version'
if (-not (Test-Path -LiteralPath $engineVersionPath)) { throw "Engine Build.version not found: $engineVersionPath" }
$engineVersion = Get-Content -LiteralPath $engineVersionPath -Raw | ConvertFrom-Json
if ($engineAssociation -match '^\d+\.\d+(\.\d+)?$') {
    $engineActual = "$($engineVersion.MajorVersion).$($engineVersion.MinorVersion)"
    if ($engineAssociation.Split('.').Count -eq 3) { $engineActual += ".$($engineVersion.PatchVersion)" }
    if ($engineAssociation -ne $engineActual) { throw "EngineAssociation '$engineAssociation' does not match installed engine '$engineActual'." }
}
if ($Python) {
    $enginePythonCandidates = @(Get-ChildItem -LiteralPath (Join-Path $EngineRoot 'Engine/Binaries/ThirdParty/Python3') -Filter python.exe -File -Recurse)
    if ($enginePythonCandidates.Count -ne 1) { throw 'Expected one bundled engine python.exe; cannot select an interpreter unambiguously.' }
    $enginePythonCandidates[0].FullName
} else {
    (Resolve-Path -LiteralPath $EngineRoot).Path
}
