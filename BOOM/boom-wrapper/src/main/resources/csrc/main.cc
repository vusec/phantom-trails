#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <iostream>
#include <optional>

#include <fcntl.h>
#include <sys/stat.h>
#include <sys/types.h>

#include "Taint.h"
#include "args.h"
#include "debug.h"

#include "Classification.h"
#include "Simulator.h"

#define STARTUP_TICKS 1200
#define MAX_INSTR_TICKS 1300

#define MIN_CODE_SIZE 8
#define DATA_PADDING_LEN 8

/// Global objects used by the verilated model.
bool done_reset;
bool verbose;
double cur_time = 0;
double sc_time_stamp() { return cur_time; }

/// Used for dummy tainted stores.
uint8_t dummy[8];

/// Artificially introduce new taint to prevent libAFL from reading 0 taint in
/// some edge cases.
static void dummyStore(uint8_t n) {
  taint_set_label(1, &dummy[0], 1);

  switch (n) {
  case 0:
    dummy[7] = dummy[0];
    dummy[2] = dummy[0];
    break;
  case 1:
    dummy[4] = dummy[0];
    dummy[1] = dummy[0];
    break;
  case 2:
    dummy[5] = dummy[0];
    dummy[3] = dummy[0];
    break;
  case 3:
    dummy[6] = dummy[0];
    break;
  }
}

/// Everything we might want to log at each cycle.
static void loggingCallback(Simulator &sim, const args_t args) {
  if (args.printCycles) {
    std::cerr << "================ CYCLE " << std::dec << sim.ticks
              << "==============\n\n";
  }
  if (args.printROB) {
    std::cerr << "\"robState\": " << sim.getRobState().to_string() << ",\n";
  }
  if (args.printLSQ) {
    std::cerr << "\"LSQ\": {\n" << sim.getLSQ().to_string() << "\n}\n";
  }
  if (args.printRegFile) {
    std::cerr << "\"REGFILE\": {\n" << sim.printRegFile() << "\n}\n";
  }
  if (args.printBIM) {
    std::string bimDiff = sim.printBimDiff();
    if (bimDiff != "")
      std::cerr << "\"BIM DIFF\": {\n" << bimDiff << "\n}\n";
  }
  if (args.printLoop) {
    std::string loopDiff = sim.printLoopDiff();
    if (loopDiff != "")
      std::cerr << "\"LOOP DIFF\": {\n" << loopDiff << "\n}\n";
  }
  if (args.printMSHR) {
    std::cerr << "\"MSHRs\": {\n" << sim.getMSHRs().to_string() << "\n}\n";
  }
}

int main(int argc, char **argv) {
  // Parse command-line args.
  const args_t args(argc, argv);

  // Create simulation.
  Simulator sim(argc, argv, args.romPath, args.codeRegions,
                args.forbiddenRegions, args.verboseSim, args.verboseISA);

  // Start by tainting all buffers (later we can re-run on specific buffers if
  // needed.)
  TaintSource curTaintSrc = TaintSource::ALL;
  while (curTaintSrc != TaintSource::UNKNOWN) {
    // -------------------------- Initialization ------------------------------
    // Go to initial state.
    sim.doWarmup();

    // Load initialization code into the simulation.
    size_t initSize = 0;
    if (args.initCodePath)
      initSize = sim.appendToDram(args.initCodePath);

// Put the AFL++ forkserver after the long warmup.
#ifdef __AFL_HAVE_MANUAL_CONTROL
    if (curTaintSrc == TaintSource::ALL)
      __AFL_INIT();
#endif

    dummyStore(0);

    // Load program to run.
    size_t progSize = sim.appendToDram(args.programPath);

    // Taint everything.
    sim.taintAllMemory();

    // This saves the input to the output folder (if storing all inputs
    // was enabled by the user).
    fuzzInputCallback(args.programPath);
    if (args.memdumpPath.size())
      sim.memory.dumpMemory(sim.occupiedMemSize, args.memdumpPath.c_str());

    // Run the architectural simulation and untaint all architecturally-accessed
    // memory.
    size_t nArchInsts =
        sim.untaintArchMem(initSize, progSize, args.spikeCyclesPerInst);
    if (nArchInsts == 0) {
      TRACE("[SIM] The program was discarded by architectural simulation: "
            "exiting.\n");
      return 0;
    }

    dummyStore(1);

    // TODO: this is just a hack because we don't have multiple labels, so the
    // second time around we avoid tainting memory and just taint MDS buffers.
    if (curTaintSrc != TaintSource::ALL and curTaintSrc != TaintSource::MEMORY)
      sim.untaintAllMemory();

    // --------------------- Cycle-Accurate Simulation -------------------------
    CrashInfo crash;
    TRACE("[SIM] Running cycle-accurate simulation for %ld instructions.\n",
          nArchInsts);

    while (sim.retired < nArchInsts + 1 and
           sim.ticks < sim.last_retired + MAX_INSTR_TICKS) {
      auto busyInstructions = sim.getBusyInstructions();
      bool stuck = sim.step();
      // Make sure this is the last iteration of the loop if the
      // simulation is stuck.
      if (stuck)
        sim.retired = nArchInsts + 1;
      cur_time++;

      if (args.mds && args.mdsTaintCycle > 0 &&
          sim.ticks == args.mdsTaintCycle) {
        TRACE("[MDS] ====== Initialization Done =======");
        sim.taintMdsBuffers(Simulator::taintedLbl);
      }

      completedCycleCallback(sim.ticks);
#ifdef DEBUG
      loggingCallback(sim, args);
#endif

      // Prevent overtainting by cleaning the ICache taint.
      sim.untaintICache();

      // --------------------- Detection ---------------------------
      if (not crash.taintFound) {
        // Check if the sinks are tainted.
        if (auto taintInfo = sim.checkTaintSinks())
          crash.recordTaint(sim, *taintInfo, busyInstructions);
      } else {
        // Keep track of the tainting instruction while we wait for the flush.
        crash.updateTaintInstr(sim);
        // If the tainting instruction is retiring without an exception, the
        // taint is architectural.
        if (crash.isTaintArchitectural) {
          TRACE("Taint instruction is about to commit!");
          break;
        }
      }

      // Detect any pipeline flush.
      if (sim.isFlushing()) {
        auto flushInfo = sim.getFlushInfo();
        TRACE(
            "[SIM] Pipeline flush detected: Cycle:%lu Type=%s  Cause=%s PC=%lx "
            "RobEntry=[%d][%d]\n",
            sim.ticks, print(flushInfo.type), print(flushInfo.cause),
            flushInfo.inst.pc, flushInfo.inst.robIdx, flushInfo.inst.robBank);

        dummyStore(2);

        if (crash.taintFound) {
          if (crash.recordFlush(sim, flushInfo))
            break;
          else
            TRACE("[SIM] Flush is not relevant, ignoring...\n");
        } else if (flushInfo.type == FlushType::EXCEPTION and
                   (flushInfo.cause == FlushCause::ILLEGAL_INSTRUCTION or
                    flushInfo.cause == FlushCause::FETCH_ACCESS)) {
          TRACE("[SIM] Reached an illegal instruction, exiting.\n");
          completedSimCallback();
          return 0;
        }
      }
      // --------------------- End Detection ---------------------------
    }

    TRACE("[SIM] Ended Simulation. n_retired=%lu   ticks=%lu\n", sim.retired,
          sim.ticks);

    completedSimCallback();

    // Crash if sinks were tainted at any point of the execution.
    if (crash.taintFound) {
      std::string reason = crash.classify(sim, curTaintSrc);

      /// If we're looking for MDS, we need an extra run.
      /// TODO: Do something more elegant than string matching.
      if (args.mds and reason.rfind("Meltdown_", 0) == 0) {
        curTaintSrc = getNextTaintSource(curTaintSrc);

        if (curTaintSrc != TaintSource::UNKNOWN) {
          cur_time = 0;
          sim.reset();
          TRACE("\n ================ [SIM] Starting again\n\n");
          continue;
        }
      }

      crash.abort(args.programPath, args.printCrashReport);
    } else {
      // If we didn't find anything we're done.
      break;
    }
  }

  return 0;
}
