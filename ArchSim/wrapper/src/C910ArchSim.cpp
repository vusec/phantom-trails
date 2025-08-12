#include "C910ArchSim.h"

#include <cstdlib>
#include <sys/stat.h>

#include "riscv-isa-sim/riscv/cfg.h"

#define C910_RAM_BASE 0x0
#define C910_FUZZER_CODE_PADDR 0x6000
#define C910_RESET_VECTOR 0x0

static const cfg_t buildC910SpikeConfig(uint64_t ramBase, size_t ramSize) {
  return {/*.initrd_bounds =*/{0, 0},
          /*.bootargs =*/nullptr,
          /*.isa =*/DEFAULT_ISA,
          /*.priv =*/DEFAULT_PRIV,
          /*.varch =*/DEFAULT_VARCH,
          /*.misaligned =*/true,
          /*.endianness =*/endianness_little,
          /*.pmpregions =*/16,
          /*.mem_layout =*/std::vector<mem_cfg_t>{{ramBase, ramSize}},
          /*.hartids =*/{0},
          /*.real_time_clint =*/false,
          /*.trigger_count =*/4};
}

C910ArchSim::C910ArchSim(const uint8_t *initCode, size_t initCodeSize, const uint8_t *prog,
                                 size_t progSize, size_t ramSize, bool verbose)
    : ArchSim(C910_RAM_BASE, ramSize, C910_RESET_VECTOR,
                  buildC910SpikeConfig(C910_RAM_BASE, ramSize), verbose) {
  mem.store(C910_FUZZER_CODE_PADDR, progSize, prog);
  mem.store(C910_RESET_VECTOR, initCodeSize, initCode);
  addCodeRegion(C910_FUZZER_CODE_PADDR, C910_FUZZER_CODE_PADDR + progSize);
}
