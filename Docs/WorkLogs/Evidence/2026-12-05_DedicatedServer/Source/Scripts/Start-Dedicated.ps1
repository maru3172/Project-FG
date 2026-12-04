param(
    [ValidateRange(0,4)][int]$Clients = 1,
    [string]$EngineRoot = 'C:/Program Files/Epic Games/UE_5.8'
)
$ErrorActionPreference = 'Stop'
$dedicatedPython = Join-Path $EngineRoot 'Engine/Binaries/ThirdParty/Python3/Win64/python.exe'
& $dedicatedPython -X utf8 (Join-Path $PSScriptRoot 'dedicated_server.py') start --engine-root $EngineRoot --clients $Clients
if ($LASTEXITCODE -ne 0) { throw 'Dedicated server startup failed.' }
Write-Output 'Three dedicated region servers are starting. Game clients open after readiness. Use Status-Dedicated.ps1 or Stop-Dedicated.ps1.'
