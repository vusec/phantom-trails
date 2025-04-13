#include "FetchRecorder.h"
#define STUCK_THRESHOLD 10

bool FetchRecorder::interested_in_range(uint64_t begin, uint64_t end,
                                        access_type type) {
  return type == FETCH;
}

void FetchRecorder::trace(uint64_t addr, size_t bytes, access_type type) {
  if (type != FETCH)
    return;

  for (int i = 0; i < bytes; i++)
    fetches.insert(addr + i);

  checkStuck(addr);
}

void FetchRecorder::checkStuck(uint64_t addr) {
  if (addr == lastAccessed) {
    nSameInst++;
  } else {
    nSameInst = 0;
    lastAccessed = addr;
  }

  if (nSameInst > STUCK_THRESHOLD)
    stuck = true;
}

void FetchRecorder::clean_invalidate(uint64_t addr, size_t bytes, bool clean,
                                     bool inval) {}

void FetchRecorder::reset() { fetches.clear(); }
