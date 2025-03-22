#pragma once
#include "ArchSim.h"

#include <cstdint>

class C910ArchSim : public ArchSim {
public:
  C910ArchSim(const uint8_t *initCode, size_t initCodeSize, const uint8_t *prog,
                  size_t progSize, size_t ramSize, bool verbose = false);
};
