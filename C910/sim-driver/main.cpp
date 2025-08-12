#include "FuzzerAPI.h"
#include "dump.h"
#include "simwrapper.h"

#include </clang/llvm/compiler-rt/include/tainting.h>

SimWrapper *sim = nullptr;

#ifdef __AFL_HAVE_MANUAL_CONTROL
__AFL_FUZZ_INIT();
#endif

int doSim(std::string prog, size_t cycles) {
    sim = new SimWrapper();

    // HACK: See smart_run/logical/tb/tb_verilator.v:263
    //
    // The verilator testbench code checks that at least one instruction
    // was retired every 50k cycles and errors-out if that's not the case.
    // It does so via a if (cycle_count % 50000 == 0) check. cycle_count
    // however, does not seem to be initialized to 1 by the time this
    // check is called into, instead receiving a (possibly nondeterminstic)
    // default value of 0. I suspect this is a bug in the testbench code
    // but don't have the time to investigate. Just force it to 1 here to
    // bypass the error.
    sim->top->rootp->top__DOT__cycle_count = 1;

    sim->doWarmup();

#ifdef __AFL_HAVE_MANUAL_CONTROL
    __AFL_INIT();
#endif

    unsigned loadedBytes = sim->loadInstructionsFromFile(prog);
    sim->taintAllMemory();
    sim->setRegistersTo0();
    sim->untaintUsedMemory(prog, cycles);

    // If we loaded less than one instruction just exit
    if (loadedBytes < 4) {
        std::cerr << "Loaded less than 4 bytes. Maybe you specified an empty file?" << std::endl;
        return 1;
    }

    // Main simulation loop
    bool hasFuzzingIssue = false;
    std::string fuzzingIssueStr;

#ifdef PRODUCE_TRACE
    outputDumpInfo(prog);
#endif

    for (unsigned cycle = 0; cycle < cycles; ++cycle) {
        sim->step();

#ifdef PRODUCE_TRACE
        dumpSim(sim);
        dumpTaint(sim);
#endif

        if (FLUSH_MISPRED_COND && sim->regsTainted()) {
            fuzzingIssueStr = "cond mispred taint";
            goto out_done;
        }

        if (FLUSH_MISPRED_INDIR && sim->regsTainted()) {
            if (INST_PRET)
                fuzzingIssueStr = "ret mispred taint";
            else
                fuzzingIssueStr = "indir mispred taint";

            goto out_done;
        }

        if (FLUSH_SPEC_FAIL && sim->regsTainted()) {
            fuzzingIssueStr = "spec fail taint";
            goto out_done;
        }

        if (FLUSH_ERET && sim->regsTainted()) {
            fuzzingIssueStr = "eret taint";
            goto out_done;
        }

        if (FLUSH_EXPT) {
            // Here is where we would check for PRF taint classify meltdown if
            // the chip we were using was vulnerable to Meltdown (the C910 is
            // not)

            goto out_done;
        }

        completedCycleCallback(cycle);
    }

    if (sim->regsTainted())
        fuzzingIssueStr = "undetermined taint";

out_done:
    if (fuzzingIssueStr.size() != 0)
        reportFuzzingIssue(fuzzingIssueStr, prog);

    completedSimCallback();
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 3) {
        std::cerr << argv[0] << " <inputfile> <cycles>" << std::endl;
        return 1;
    }

    const std::string program = argv[1];
    const unsigned cycles = std::atoi(argv[2]);
    if (cycles == 0) {
        std::cerr << "Invalid cycle count (or 0): " << argv[2] << "\n";
        return 1;
    }

    return doSim(program, cycles);
}
