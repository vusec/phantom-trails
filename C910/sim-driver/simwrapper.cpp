#include "simwrapper.h"

#include </clang/llvm/compiler-rt/include/tainting.h>

#include "utils.h"

SimWrapper::SimWrapper() : contextp(new VerilatedContext) {
    // For some reason we can't set the bits to all 0 or all 1
    contextp->randSeed(0x1337);
    contextp->randReset(2);

    contextp->debug(0);
    contextp->traceEverOn(false);

    top = new Vtop{contextp.get(), "TOP"};
    ramParts = RAMPARTS;
    top->clk = 0;
}

void SimWrapper::doWarmup() {
    // Number of cycles where the simulator does nothing.
    // Measured by setting a memory watchpoint on the RAM and then running
    // until it is hit.
    for (size_t cycle = 0; cycle < WARMUP_CYCLES; cycle++)
        step();
}

[[nodiscard]] uint64_t &SimWrapper::getRegister(unsigned index) {
#define REGISTER(NUM)                                                                              \
    if (index == NUM)                                                                              \
        return REG(NUM);
#include "registers.def"

    std::cerr << "Invalid register index " << index << std::endl;
    static uint64_t dummy = 0;
    return dummy;
}

bool SimWrapper::regsTainted() {
    for (unsigned i = 1; i < REGFILE_SIZE; ++i) {
        if (Tainting::check(&getRegister(i), 8))
            return true;
    }

    return false;
}

void SimWrapper::setRegistersTo0() {
#define REGISTER(NUM) getRegister(NUM) = 0;
#include "registers.def"
}

unsigned SimWrapper::loadInstructionsFromFile(std::string path) {
    const std::string_view initCode = readFile(initCodePath);
    writeToMemory(0, initCode);

    const std::string_view program = readFile(path);
    writeToMemory(0x5000, program);

    fuzzInputCallback(path);
    return program.size();
}

char *SimWrapper::getRAMPtr(uint64_t addr) {
    uint64_t ramIndex = addr % ramParts.size();
    uint64_t ramOffset = addr / ramParts.size();
    return ramParts.at(ramIndex) + ramOffset;
}

void SimWrapper::writeToMemory(uint64_t addr, std::string_view data) {
    for (uint64_t i = 0; i < data.size(); ++i)
        *getRAMPtr(i + addr) = data.at(i);
}

void SimWrapper::taintAllMemory() {
    for (char *ram : ramParts)
        Tainting::taintPtr(ram, RAM_PART_SIZE);
}

void SimWrapper::setRAMByteTaint(uint64_t addr, bool taint) {
    if (taint)
        Tainting::taintPtr(getRAMPtr(addr), 1);
    else
        Tainting::untaintPtr(getRAMPtr(addr), 1);
}

void SimWrapper::setRAMWordTaint(uint64_t addr, size_t align, bool taint) {
    uint64_t start = addr - (addr % align);
    for (int i = 0; i < align; i++)
        setRAMByteTaint(start + i, taint);
}

void SimWrapper::untaintUsedMemory(std::string path, uint64_t cycles) {
    std::string_view prog = readFile(path);
    std::string_view initCode = readFile(initCodePath);
    C910ArchSim archSim((const uint8_t *)initCode.data(), initCode.size(),
                        (const uint8_t *)prog.data(), prog.size(), TOTAL_RAM_SIZE);
    uint64_t archCycles = archSim.run(cycles);
    if (archCycles == 0) {
        std::cerr << "Program was discarded by architectural simulator, see logs" << std::endl;
        exit(0);
    }

    // Untaint all used addresses.
    // We Untaint some memory around untainted addresses. Avoid false positives
    // when nearby memory is read (e.g., memory in the same word).
    for (uint64_t addr : archSim.getAccessedMem())
        setRAMWordTaint(addr, 8, false);

    // Untaint all used instructions
    // TODO: This assumes all instructions are 4-bytes, so we under-taint
    // Probably not a huge deal, but would be more accurate if we supported
    // RISC-V C here.
    for (uint64_t addr : archSim.getExecutedInsts())
        setRAMWordTaint(addr, 4, false);

    // TODO: Until we implement taint washing of the I-Cache, we
    // Must untaint all instructions, whether architecturally executed
    // or not, as we will get spurrious taint in the register file from
    // immediates and the like.
    for (uint16_t i = 0x5000; i < 0x5000 + prog.size(); i++)
        setRAMByteTaint(i, false);
}

void SimWrapper::step() {
    cycle += 1;
    if (contextp->gotFinish()) {
        std::cout << "got finish" << std::endl;
        exit(0);
    }
    contextp->timeInc(1);
    top->clk = !top->clk;
    top->eval();
}
