#pragma once

#include <cstdint>
#include <set>

#include "riscv-isa-sim/riscv/memtracer.h"

/// Record the addresses of all fetched instructions.
struct FetchRecorder : public memtracer_t {
public:
  bool interested_in_range(uint64_t begin, uint64_t end, access_type type) override;
  void trace(uint64_t addr, size_t bytes, access_type type) override;
  void clean_invalidate(uint64_t addr, size_t bytes, bool clean, bool inval) override;
  void reset();

  bool stuck = false;
  std::set<uint64_t> fetches;

private:
  uint64_t lastAccessed = 0;
  uint64_t nSameInst = 0;
  void checkStuck(uint64_t addr);
};
