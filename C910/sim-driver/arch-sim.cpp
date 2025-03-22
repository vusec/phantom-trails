#include <cstdint>
#include <iomanip>
#include <iostream>
#include <string>

#include "C910ArchSim.h"
#include "chip-params.h"
#include "utils.h"

int main(int argc, char **argv) {
    if (argc != 3) {
        std::cerr << argv[0] << " <inputfile> <cycles>" << std::endl;
        return 1;
    }

    const std::string path = argv[1];
    const unsigned cycles = std::atoi(argv[2]);

    std::string_view prog = readFile(path);
    std::string_view initCode = readFile(initCodePath);
    C910ArchSim archSim((const uint8_t *)initCode.data(), initCode.size(),
                        (const uint8_t *)prog.data(), prog.size(), TOTAL_RAM_SIZE, true);
    uint64_t archCycles = archSim.run(cycles);
    if (archCycles == 0) {
        std::cerr << "Program was discarded by architectural simulator, see logs" << std::endl;
        exit(0);
    }

    std::cout << "Executed Insts: ";
    for (uint64_t addr : archSim.getExecutedInsts())
        std::cout << std::hex << std::setw(4) << std::setfill('0') << addr << " ";
    std::cout << "\n";

    std::cout << "Accessed Mem: ";
    for (uint64_t addr : archSim.getAccessedMem())
        std::cout << std::hex << std::setw(4) << std::setfill('0') << addr << " ";
    std::cout << "\n";

    return 0;
}
