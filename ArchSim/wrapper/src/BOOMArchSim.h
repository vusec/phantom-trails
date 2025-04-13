#pragma once
#include <cstdint>

#include "ArchSim.h"
#include "riscv-isa-sim/riscv/cfg.h"

class BOOMArchSim : public ArchSim {
public:
  /// Create a Spike simulation for BOOM.
  /// \param romCode Buffer containing the ROM code, typically jumps to DRAM.
  /// \param romCodeSize Size of the ROM code.
  /// \param initCode Buffer containing the initialization code, placed at the
  ///                 beginning of DRAM. Hooks are disabled for this code.
  /// \param initCodeSize Size of the initialization code.
  /// \param program Buffer containing the program to run, placed right after
  ///                the initialization code.
  /// \param programSize Size of the program.
  /// \param codeRegions The user can manually specify which regions of the
  ///                    program contain code, useful for debugging if e.g.
  ///                    the loaded program also contains data.
  /// \param forbiddenRegions Regions that should never be accessed
  ///                         architecturally by the program, used for MDS.
  /// \param ramSize Size in bytes of the DRAM.
  /// \param verbose Print logs.
  BOOMArchSim(const uint8_t *romCode, size_t romCodeSize,
              const uint8_t *initCode, size_t initCodeSize,
              const uint8_t *program, size_t programSize,
              const std::vector<CodeRegion> &codeRegions,
              const std::vector<CodeRegion> &forbiddenRegions, size_t ramSize,
              bool verbose);

private:
  std::unique_ptr<rom_device_t> bootRom;
};
