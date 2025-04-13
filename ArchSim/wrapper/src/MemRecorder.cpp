#include "MemRecorder.h"

#include <cstdint>

bool MemRecorder::interested_in_range(uint64_t begin, uint64_t end,
                                      access_type type) {
  return type == LOAD || type == STORE;
}

void MemRecorder::trace(uint64_t addr, size_t bytes, access_type type) {
  if (type == STORE) {
    for (int i = 0; i < bytes; i++)
      stores.insert(addr + i);
  } else if (type == LOAD) {
    // If a memory address is first stored to, then loaded from,
    // we consider it a secret due to STL forwarding. This is
    // because the _initial_ value at that address is never
    // *read* architecturally, however it may still be pulled
    // into the PRF due to STL forwarding.
    for (int i = 0; i < bytes; i++) {
      if (stores.count(addr + i) == 0)
        loads.insert(addr + i);
    }
  }
}

void MemRecorder::clean_invalidate(uint64_t addr, size_t bytes, bool clean,
                                   bool inval) {}

void MemRecorder::reset() {
  stores.clear();
  loads.clear();
}
