#pragma once
#include "simwrapper.h"
#include <string>

void outputDumpInfo(std::string binName);
void dumpSim(SimWrapper *sim);
void dumpTaint(SimWrapper *sim);
