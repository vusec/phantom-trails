#pragma once

#include <cstdint>
#include <set>

#include "riscv-isa-sim/riscv/memtracer.h"

/// Record the addresses of all loads & stores.
struct MemRecorder : public memtracer_t {
public:
  bool interested_in_range(uint64_t begin, uint64_t end, access_type type) override;
  void trace(uint64_t addr, size_t bytes, access_type type) override;
  void reset();
  void clean_invalidate(uint64_t addr, size_t bytes, bool clean, bool inval) override;

  std::set<uint64_t> stores;
  std::set<uint64_t> loads;
};
