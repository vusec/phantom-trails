#include "MMIODevice.h"

#include <cassert>
#include <cstdint>
#include <cstdlib>
#include <cstring>

MMIODevice::MMIODevice(uint64_t base, size_t size, const char *name)
    : base(base), size(size), name(name) {
  // Fake device memory is zeroed by default
  // https://stackoverflow.com/a/7546745
  mem = new uint8_t[size]();
}

bool MMIODevice::load(reg_t addr, size_t len, uint8_t *bytes) {
  if (addr >= size)
    return false;

  uint8_t *realAddr = &mem[addr];
  memcpy(bytes, realAddr, len);

  return true;
}

bool MMIODevice::store(reg_t addr, size_t len, const uint8_t *bytes) {
  if (addr >= size)
    return false;

  uint8_t *realAddr = &mem[addr];
  memcpy(realAddr, bytes, len);

  return true;
}
