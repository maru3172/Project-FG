param([string]$EngineRoot)
$ErrorActionPreference = 'Stop'
$EngineRoot = & (Join-Path $PSScriptRoot 'Resolve-Engine.ps1') -EngineRoot $EngineRoot
& (& (Join-Path $PSScriptRoot 'Resolve-Engine.ps1') -EngineRoot $EngineRoot -Python) -X utf8 (Join-Path $PSScriptRoot 'dedicated_server.py') status
