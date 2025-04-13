#include "BOOMArchSim.h"

#include <assert.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>

#define BOOM_ROM_ADDR 0x10000
#define BOOM_RAM_BASE 0x80000000

static const cfg_t buildBOOMSpikeConfig(uint64_t ramBase, size_t ramSize) {
  return {/*.initrd_bounds =*/{0, 0},
          /*.bootargs =*/nullptr,
          /*.isa =*/DEFAULT_ISA,
          /*.priv =*/DEFAULT_PRIV,
          /*.varch =*/DEFAULT_VARCH,
          /*.misaligned =*/false,
          /*.endianness =*/endianness_little,
          /*.pmpregions =*/16,
          /*.mem_layout =*/std::vector<mem_cfg_t>{{ramBase, ramSize}},
          /*.hartids =*/{0},
          /*.real_time_clint =*/false,
          /*.trigger_count =*/4};
}

static const std::vector<char> alignRom(const uint8_t *romCode,
                                        size_t romCodeSize) {
  std::vector<char> rom(romCode, romCode + romCodeSize);
  const int align = 0x1000;
  rom.resize((rom.size() + align - 1) / align * align);

  return rom;
}

using CodeRegion = ArchSim::CodeRegion;

BOOMArchSim::BOOMArchSim(const uint8_t *romCode, size_t romCodeSize,
                         const uint8_t *initCode, size_t initCodeSize,
                         const uint8_t *program, size_t programSize,
                         const std::vector<CodeRegion> &codeRegions,
                         const std::vector<CodeRegion> &forbiddenRegions,
                         size_t ramSize, bool verbose)
    : ArchSim(BOOM_RAM_BASE, ramSize, BOOM_ROM_ADDR,
              buildBOOMSpikeConfig(BOOM_RAM_BASE, ramSize), verbose) {

  // Add ROM.
  bootRom.reset(new rom_device_t(alignRom(romCode, romCodeSize)));
  bus.add_device(BOOM_ROM_ADDR, bootRom.get());

  // Add RAM.
  mem.store(0, initCodeSize, initCode);
  mem.store(initCodeSize, programSize, program);

  // Mark regions.
  // If no codeRegions are provided, all the program bytes are considered code.
  if (codeRegions.size() > 0)
    setCodeRegions(codeRegions);
  else
    addCodeRegion(initCodeSize, initCodeSize + programSize);

  for (const auto &r : forbiddenRegions)
    proc->forbidden_regions.emplace_back(r.first, r.second);

  // BOOM-specific devices
  bus.add_device(PLIC_BASE, new MMIODevice(PLIC_BASE, PLIC_SIZE, "plic"));
  bus.add_device(0, new MMIODevice(0, 4096, "debug-controller@0"));
  bus.add_device(0x3000, new MMIODevice(0x3000, 4096, "error-device@3000"));
  bus.add_device(0x4000, new MMIODevice(0x4000, 4096, "boot-address-reg@4000"));
  bus.add_device(0x100000,
                 new MMIODevice(0x100000, 4096, "clock-gater@100000"));
  bus.add_device(0x110000,
                 new MMIODevice(0x110000, 4096, "tile-reset-setter@110000"));
  bus.add_device(0x2010000,
                 new MMIODevice(0x2010000, 4096, "cache-controller@2010000"));

  // Allow accessing init vector, ROM code and RAM code.
  // Accessing all other devices is prohibited (i.e., causes discarding).
  allowedDevices.push_back({0x4000, 4096});
  allowedDevices.push_back({BOOM_ROM_ADDR, 4096});
  allowedDevices.push_back({BOOM_RAM_BASE, ramSize});
}
