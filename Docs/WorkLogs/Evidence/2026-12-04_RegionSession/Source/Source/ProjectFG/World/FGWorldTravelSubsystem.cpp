#include "World/FGWorldTravelSubsystem.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

FString UFGWorldTravelSubsystem::GetLocalRegionServer(int32 RegionIndex) const
{
	FString Ports;
	if (!FParse::Value(FCommandLine::Get(),TEXT("FGLocalRegionPorts="),Ports,false)) { return {}; }
	TArray<FString> Entries;Ports.ParseIntoArray(Entries,TEXT(","),false);
	int32 Port=0;
	if (!Entries.IsValidIndex(RegionIndex) || !LexTryParseString(Port,*Entries[RegionIndex]) || Port<1024 || Port>65535) { return {}; }
	return FString::Printf(TEXT("127.0.0.1:%d"),Port);
}
