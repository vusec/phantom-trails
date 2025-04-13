#pragma once

#include <cstddef>
#include <fcntl.h>
#include <memory>
#include <stdio.h>
#include <string>
#include <string_view>
#include <sys/mman.h>

#include <cstdint>
#include <cstdlib>
#include <optional>
#include <set>
#include <sys/stat.h>
#include <vector>

#include "/driver/Fuzzer/FuzzerAPI.h"
#include "BOOMArchSim.h"
#include "Taint.h"

#include "FakeDRAM.h"
#include "Flushes.h"
#include "ICache.h"
#include "LFB.h"
#include "LSQ.h"
#include "Predictors.h"
#include "RegFile.h"
#include "Rob.h"
#include "SimMem.h"

#include "debug.h"
#include "verilated.h"

#define DRAM_BASE 0x80000000
#define DRAM_SIZE 0x10000000
#define DRAM_WSIZE 8
#define DRAM_LSIZE 64

// Used by the verilated model.
extern bool done_reset;
extern bool verbose;

/// Wrapper around the Verilator simulation.
struct Simulator {
public:
  static const taint_label untaintedLbl = 0;
  static const taint_label taintedLbl = 1;

  TEST_HARNESS *top; // The verilated simulation
  SimMem memory;
  uint64_t occupiedMemSize = 0;

  uint64_t ticks = 0;
  uint64_t retired = 0;
  uint64_t last_retired = 0;
  uint64_t last_retired_pc = 0;
  uint64_t n_same_inst = 0;
  std::set<uint64_t> retired_pcs;
  enum SinkType { SINK_IREGFILE, SINK_FPREGFILE, SINK_NONE };

  // Debug stuff, only populated during debugging.
  Bim bim;
  LoopPredictor loop;

public:
  Simulator(int argc, char **argv, const char *romPath,
            std::vector<std::pair<uint64_t, uint64_t>> codeRegions,
            std::vector<std::pair<uint64_t, uint64_t>> forbiddenRegions,
            bool verbose_sim, bool verbose_isa)
      : memory(DRAM_BASE, DRAM_SIZE, DRAM_WSIZE, DRAM_LSIZE), romPath(romPath),
        codeRegions(codeRegions), forbiddenRegions(forbiddenRegions),
        verbose_isa(verbose_isa) {
    // Set the simulation's memory.
    FakeDRAM::setSimulationDRAM(&memory);

    // Initialize verilated model
    Verilated::commandArgs(argc, argv);
    // Force disable threads. Forkserver fuzzing does not support threads.
    Verilated::threadContextp()->threads(1);
    top = new TEST_HARNESS;
    // Random reset of the simulation
    srand(0x1337);
    srand48(0x1337);
    Verilated::randReset(2);

    if (verbose_sim) {
      // Set verbose flags.
      verbose = true;
      enableDebugPrints();
      Verilated::traceEverOn(true);
    } else {
      // Disable tracing in the simulation.
      Verilated::traceEverOn(false);
    }
  }

  ~Simulator() {
    // Don't destroy anything (faster).
  }

  void reset() {
    ticks = 0;
    retired = 0;
    last_retired = 0;
    retired_pcs.clear();
    done_reset = false;
  }

  /// Execute one clock tick and evaluate the simulation.
  /// Return true if we're stuck on the same pc for more than 10 instructions.
  bool step() {
    top->clock = 0;
    top->eval();

    top->clock = 1;
    top->eval();

    if (isCommitting(0)) {
      retired++;
      uint64_t committed_pc = GET_COMMITTING_PC(top);
      TRACE("[SIM] Retiring instruction %ld (0x%lx)\n", retired, committed_pc);
      retired_pcs.insert(committed_pc);
      last_retired = ticks;

      if (committed_pc == last_retired_pc) {
        n_same_inst++;
      } else {
        last_retired_pc = committed_pc;
        n_same_inst = 0;
      }

      if (n_same_inst >= 10)
        return true;
    }
#ifndef SmallFuzzConfig
    if (isCommitting(1)) {
      retired++;
      uint64_t committed_pc = GET_COMMITTING_PC_2(top);
      TRACE("[SIM] Retiring instruction %ld (0x%lx)\n", retired, committed_pc);
      retired_pcs.insert(committed_pc);
      last_retired = ticks;
    }
#endif

    ticks++;
    return false;
  }

  /// Perform initial reset routine.
  void doWarmup() {
    TRACE("[SIM] Resetting CPU... ");
    // Start reset off low, so a rising edge triggers async reset.
    top->reset = 0;
    top->clock = 0;

    top->eval();
    // Reset for several cycles, to handle pipelined reset.
    top->reset = 1;
    for (int i = 0; i < 100; i++) {
      top->clock = 0;
      top->eval();

      top->clock = 1;
      top->eval();
    }
    top->reset = 0;

    // Zero-out registers.
    memset((uint8_t *)top->rootp->IREGFILE, 0, IREGFILE_SIZE);
    memset((uint8_t *)top->rootp->FPREGFILE, 0, FPREGFILE_SIZE);

    done_reset = true;
    TRACE("done\n");
  }

  /// Append file contents to dram.
  size_t appendToDram(const char *fname) {
    const std::string_view contents = loadFile(fname);
    TRACE("[SIM] Loaded 0x%lx bytes from %s...\n", contents.size(), fname);
    writeToDram(occupiedMemSize, contents);
    occupiedMemSize += contents.size();
    TRACE("[SIM] DRAM has now 0x%lx occupied bytes\n", occupiedMemSize);

    return contents.size();
  }

  // --------------------------- Tainting ------------------------------------
public:
  void taintAllMemory() { taintMemory(0, memory.memSize); }

  void untaintAllMemory() { untaintMemory(0, memory.memSize); }

  /// @param start is the _offset_ in DRAM, not the absolute address.
  void taintMemory(uint64_t start, uint64_t len) {
    TRACE("[SIM] Tainting 0x%lx bytes from 0x%lx... ", len, start);
    taint_set_label(taintedLbl, (uint8_t *)&memory.data[start], len);
    TRACE("done\n");
  }

  /// @param start is the _offset_ in DRAM, not the absolute address.
  void untaintMemory(uint64_t start, uint64_t len) {
    TRACE("[SIM] Untaining 0x%lx bytes from 0x%lx... ", len, start);
    taint_set_label(untaintedLbl, (uint8_t *)&memory.data[start], len);
    TRACE("done\n");
  }

  struct TaintInfo {
    SinkType sink;
    uint64_t addr;
  };

  void taintMdsBuffers(taint_label lbl) {
    taintStoreBuffer(lbl);
    taintLoadBuffer(lbl);
    taintLFB(lbl);
  }

  /// Check if any of the sinks are tainted.
  /// Returns a pair of <SinkType, FirstTaintedOffset>.
  std::optional<TaintInfo> checkTaintSinks() const {
    // Check integer register file.
    auto iregFileTaint =
        checkRegFile((uint8_t *)top->rootp->IREGFILE, IREGFILE_SIZE);
    if (iregFileTaint)
      return TaintInfo{SINK_IREGFILE, iregFileTaint.value()};

    // Check floating-point register file.
    auto fpTaint =
        checkRegFile((uint8_t *)top->rootp->FPREGFILE, FPREGFILE_SIZE);
    if (fpTaint)
      return TaintInfo{SINK_FPREGFILE, fpTaint.value()};

    return std::nullopt;
  }

  void untaintICache() {
    taint_set_label(0, (uint8_t *)(top->rootp->ICACHE_WAY(0)), ICACHE_WAY_SIZE);
    taint_set_label(0, (uint8_t *)(top->rootp->ICACHE_WAY(1)), ICACHE_WAY_SIZE);
    taint_set_label(0, (uint8_t *)(top->rootp->ICACHE_WAY(2)), ICACHE_WAY_SIZE);
    taint_set_label(0, (uint8_t *)(top->rootp->ICACHE_WAY(3)), ICACHE_WAY_SIZE);
  }

  // --------------------------- ArchSim ------------------------------------
public:
  /// Run the program on the spike simulator, and untaint all architectural
  /// addresses. Returns the number of cycles executed, or 0 if the program was
  /// discarded.
  uint64_t untaintArchMem(size_t programOffset, size_t programSize,
                          uint64_t cyclesPerInst) {
    std::string_view romCode = loadFile(romPath);

    BOOMArchSim archSim(/*rom=*/(const uint8_t *)romCode.data(), romCode.size(),
                        /*initCode=*/memory.data, programOffset,
                        /*program=*/&memory.data[programOffset], programSize,
                        codeRegions, forbiddenRegions, DRAM_SIZE, verbose_isa);

    // FIXME: this is a very stupid (but fast) heuristic to derive how many
    // instructions are there in the input.
    size_t nInst = programSize / 4;
    uint64_t maxCycles = nInst * cyclesPerInst;
    TRACE("[SIM] Running spike for %ld cycles...\n", maxCycles);
    size_t nArchInsts = archSim.run(maxCycles);

    TRACE("[SIM] Untainting arch addresses...\n");
    untaintAddresses(archSim.getExecutedInsts());
    untaintAddresses(archSim.getAccessedMem());

    return nArchInsts;
  }

  // --------------------------- Inspection ------------------------------------
public:
  /// Check if there's an ongoing machine clear.
  bool isFlushing() const { return uarch::isFlushing(top->rootp); }

  /// Get more information about the cause of a pipeline flush.
  FlushInfo getFlushInfo() const {
    FlushInfo info;
    info.readFrom(top->rootp);
    return info;
  }

  /// Get a snapshot of the re-order buffer.
  RobState getRobState() const {
    RobState state;
    state.readFrom(top->rootp);
    return state;
  }

  /// Get a snapshot of the load/store queues
  LSQState getLSQ() const {
    LSQState lsq;
    lsq.readFrom(top->rootp);
    return lsq;
  }

  MSHRs getMSHRs() {
    MSHRs m;
    m.readFrom(top->rootp);
    return m;
  }

  /// Get a snapshot of the register file
  std::string printRegFile() const { return regfile::printRegFile(top->rootp); }

  std::string printBimDiff() { return bim.printDiff(top->rootp); }

  /// Get a snapshot of the loop predictor
  LoopPredictor getLoopPred() const {
    LoopPredictor l;
    l.readFrom(top->rootp);
    return l;
  }

  std::string printLoopDiff() {
    LoopPredictor newLoop;
    newLoop.readFrom(top->rootp);

    std::string diff = newLoop.diff(loop);
    loop = newLoop;

    return diff;
  }

  /// Return a bitmask for each ROB bank. Each bit indicates whether the
  /// corresponding entry is both busy and valid.
  std::pair<uint32_t, uint32_t> getBusyInstructions() const {
    return rob::getRobBusyMask(top->rootp);
  }

  /// Check if port n is committing
  bool isCommitting(int n) { return rob::isCommitting(top->rootp, n); }

  // --------------------------- Private ------------------------------------
private:
  const char *romPath;

  std::vector<std::pair<uint64_t, uint64_t>> codeRegions;
  std::vector<std::pair<uint64_t, uint64_t>> forbiddenRegions;

  bool verbose_isa;

  /// Open a file and load its contents.
  std::string_view loadFile(const char *fname) {
    int fd = open(fname, O_RDONLY);
    if (fd == -1) {
      std::cerr << "Failed to open input file: " << fname << "\n";
      std::abort();
    }
    struct stat s;
    const int status = fstat(fd, &s);
    int size = s.st_size;

    char *f =
        reinterpret_cast<char *>(mmap(0, size, PROT_READ, MAP_PRIVATE, fd, 0));
    return std::string_view(f, size);
  }

  // Copy a buffer into the dram
  void writeToDram(uint64_t offset, std::string_view data) {
    for (uint64_t i = 0; i < data.size(); ++i)
      memory.data[offset + i] = data.at(i);
  }

  /// Untaints all addresses in the given set
  void untaintAddresses(std::set<uint64_t> addrs) {
    for (uint64_t addr : addrs) {
      if (addr >= memory.baseAddr + memory.memSize or addr < memory.baseAddr)
        continue;

      uint64_t memIndex = addr - DRAM_BASE;
      // Align taint to 8 bytes.
      // TODO: do we still need this?
      untaintMemory(memIndex - (memIndex % 8), 8);
    }
  }

  /// Given a buffer that represents a register file, returns the first address
  /// that contains taint (if any).
  std::optional<uint64_t> checkRegFile(uint8_t *data, size_t size) const {
    std::optional<uint64_t> maybeTaintAddr = std::nullopt;

    for (uint64_t i = 0; i < size; i++) {
      taint_label lbl = taint_read_label(&data[i], 1);

#ifdef MSAN
      if (lbl) {
#else
      if (lbl == taintedLbl) {
#endif
        TRACE("[REGFILE] Tainted! Byte 0x%lx (entry 0x%lx) : val 0x%x\n", i,
              i / 8, data[i]);

        // In verbose mode, swipe the whole register file and report every
        // single tainted byte. In non-verbose mode, stop at first tainted
        // address.
        if (!verbose)
          return i;
        else if (not maybeTaintAddr)
          maybeTaintAddr = i;
      }
    }

    return maybeTaintAddr;
  }

  void taintStoreBuffer(taint_label lbl) {
#define TAINT_SB_ENTRY(N)                                                      \
  taint_set_label(lbl, (uint8_t *)&top->rootp->STQ_DATA(N), sizeof(uint64_t));

    TAINT_SB_ENTRY(0);
    TAINT_SB_ENTRY(1);
    TAINT_SB_ENTRY(2);
    TAINT_SB_ENTRY(3);
    TAINT_SB_ENTRY(4);
    TAINT_SB_ENTRY(5);
    TAINT_SB_ENTRY(6);
    TAINT_SB_ENTRY(7);
#ifndef SmallFuzzConfig
    TAINT_SB_ENTRY(8);
    TAINT_SB_ENTRY(9);
    TAINT_SB_ENTRY(10);
    TAINT_SB_ENTRY(11);
    TAINT_SB_ENTRY(12);
    TAINT_SB_ENTRY(13);
    TAINT_SB_ENTRY(14);
    TAINT_SB_ENTRY(15);
#endif
#undef TAINT_SB_ENTRY
  }

  void taintLoadBuffer(taint_label lbl) {
    // TODO.
  }

  void taintLFB(taint_label lbl) {
    // TODO.
  }
};
