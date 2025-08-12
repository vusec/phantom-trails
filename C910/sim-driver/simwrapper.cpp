#include "simwrapper.h"

#include </clang/llvm/compiler-rt/include/tainting.h>

#include "utils.h"

#define INIT_CODE_PADDR 0x0
#define FUZZER_CODE_PADDR 0x6000

#define PAGE_TABLE_BASE 0x1000
#define PAGE_TABLE_SIZE 0x3000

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
    writeToMemory(INIT_CODE_PADDR, initCode);

    const std::string_view program = readFile(path);
    writeToMemory(FUZZER_CODE_PADDR, program);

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

    // Untaint all page tables
    // Bytes from the page tables cause spurious taint in the TLB which is then
    // passed to PC generation logic in the IFU, causing instructions that put
    // a program-counter-influenced value in the PRF (e.g., auipc, jalr) to
    // spuriously taint the PRF.
    for (uint64_t i = PAGE_TABLE_BASE; i < PAGE_TABLE_BASE + PAGE_TABLE_SIZE; i++)
        setRAMByteTaint(i, false);
}

void SimWrapper::untaintIcache() {
    // We untaint ifdp_inst_data0 on each cycle-- see ct_ifu_ifdp.v:874.
    //
    // This line is the connection point for both instruction data coming from
    // the icache, and a wire going directly from DRAM to the IFU, bypassing
    // the icache. E.g.,
    //                                          +------- Icache
    //                                          |
    //  To IFU <---- ifdp_inst_data0 <----------+
    //                                          |
    //                                          +------- Direct line from DRAM
    //
    // By untainting ifdp_inst_data0 each cycle, we automatically untaint data
    // coming in from the icache _and_ data coming in from DRAM. We also don't
    // have to untaint the icache itself (which is slow, as the icache is
    // large)
#define IFU_INST_DATA top->rootp-> \
    top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_ifu_top__DOT__x_ct_ifu_ifdp__DOT__ifdp_inst_data0

    Tainting::untaintPtr(&IFU_INST_DATA, sizeof(IFU_INST_DATA));
}

void SimWrapper::step() {
    untaintIcache();

    cycle += 1;
    if (contextp->gotFinish()) {
        std::cout << "got finish" << std::endl;
        exit(0);
    }
    contextp->timeInc(1);
    top->clk = !top->clk;
    top->eval();
}
