#pragma once
#include <cstddef>
#include <cstdint>

#include "riscv-isa-sim/riscv/abstract_device.h"

class MMIODevice : public abstract_device_t {
public:
  MMIODevice(uint64_t base, size_t size, const char *name);
  MMIODevice(const MMIODevice &that) = delete;

  bool load(reg_t addr, size_t len, uint8_t *bytes) override;
  bool store(reg_t addr, size_t len, const uint8_t *bytes) override;

  // These are public as to allow spike to access memory in
  // ArchSim::addr_to_mem
  uint64_t size;
  uint64_t base;
  uint8_t *mem;

private:
  const char *name;
};
