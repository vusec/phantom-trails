#pragma once
#include <sys/types.h>

#include <cstdint>
#include <memory>
#include <string>
#include <vector>

// Generated during Spike build
#include "config.h"

#include "FetchRecorder.h"
#include "MMIODevice.h"
#include "MemRecorder.h"

#include "riscv-isa-sim/riscv/cfg.h"
#include "riscv-isa-sim/riscv/devices.h"
#include "riscv-isa-sim/riscv/log_file.h"
#include "riscv-isa-sim/riscv/mmu.h"
#include "riscv-isa-sim/riscv/platform.h"
#include "riscv-isa-sim/riscv/processor.h"
#include "riscv-isa-sim/riscv/simif.h"

/// Modded version of the Spike architectural emulator supporting only one
/// processor
///
/// This class should be subclassed to implement ISA emulators for specific
/// processors, e.g., BOOM.
class ArchSim : public simif_t {
public:
  using CodeRegion = std::pair<uint64_t, uint64_t>;

  ArchSim(uint64_t ramBase, size_t ramSize, uint64_t resetVector,
          cfg_t spikeCfg, bool verbose = false);

  /// Run the simulation until maxCycles or an early-exit condition is found.
  /// Returns the number of cycles that the simulation was actually ran for.
  uint64_t run(uint64_t maxCycles);

  void reset();

  /// Get all memory addresses accessed by the simulation.
  std::set<uint64_t> getAccessedMem();

  /// Get all instruction addresses executed by the simulation.
  std::set<uint64_t> getExecutedInsts();

  /// Sets valid memory regions where we expect code.
  void setCodeRegions(std::vector<CodeRegion> regions);

  /// Adds a memory region where we expect code
  void addCodeRegion(uint64_t start, uint64_t end);

protected:
  const cfg_t cfg;
  isa_parser_t isa;
  MMIODevice mem;
  bus_t bus;
  processor_t *proc;
  std::unique_ptr<clint_t> clint;

  FetchRecorder fetchRecorder;
  MemRecorder memRecorder;
  std::vector<std::pair<uint64_t, size_t>> mmioLoads;
  std::vector<std::pair<uint64_t, size_t>> mmioStores;

  bool verbose;
  bool illegalDevice;
  const bool discardIllegalJumps;

  std::vector<std::pair<uint64_t, uint64_t>> allowedDevices;
  static const size_t INSNS_PER_RTC_TICK = 100; // 10 MHz clock for 1 BIPS core
  static const size_t CPU_HZ = 1000000000;      // 1GHz CPU

private:
  /// Check if we are reading from an allowed device.
  bool isAllowedDevice(uint64_t addr, size_t len);

  /// Converts simulation address to address in the fake dram
  char *addr_to_mem(reg_t addr) override;

  /// Memory-Mapped IO simulation (load)
  bool mmio_load(reg_t addr, size_t len, uint8_t *bytes) override;

  /// Memory-Mapped IO simulation (store)
  bool mmio_store(reg_t addr, size_t len, const uint8_t *bytes) override;

  /// Callback to notify the simulation that the processor has been reset
  void proc_reset(unsigned id) override;

  /// Function that maps physical addresses to symbol names for prettier debug
  /// output.
  //  We don't use this functionality but must implement the pure virtual
  /// method so always returns nullptr
  const char *get_symbol(uint64_t paddr) override;

  const cfg_t &get_cfg() const override;

  const std::map<size_t, processor_t *> &get_harts() const override;

private:
  std::map<uint64_t, processor_t *> harts;
  uint64_t resetVector;
};
