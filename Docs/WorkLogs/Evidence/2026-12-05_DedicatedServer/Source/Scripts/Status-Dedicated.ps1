param([string]$EngineRoot = 'C:/Program Files/Epic Games/UE_5.8')
& (Join-Path $EngineRoot 'Engine/Binaries/ThirdParty/Python3/Win64/python.exe') -X utf8 (Join-Path $PSScriptRoot 'dedicated_server.py') status
