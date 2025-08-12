#pragma once

#include <cstdint>
#include <iostream>
#include <memory>
#include <vector>

#include "Vtop.h"
#include "Vtop__Syms.h"

#include "FuzzerAPI.h"
#include "FuzzerCoverage.h"

#include "C910ArchSim.h"
#include "chip-params.h"

class SimWrapper {
  public:
    SimWrapper();

    /// Performs the initial warmup of the simulator that does not read any
    /// program input from memory
    void doWarmup();

    bool regsTainted();

    void setRegistersTo0();

    void taintAllMemory();

    void untaintUsedMemory(std::string path, uint64_t cycles);

    unsigned loadInstructionsFromFile(std::string path);

    void untaintIcache();

    void step();

    /// The top module--This is public to allow the simulation loop to inspect all
    /// the state (to find flush signals, etc.)
    // Don't delete top (so, no unique_ptr) as this wastes fuzzing time.
    Vtop *top = nullptr;

  private:
    /// Pointers to the fake RAM used in the simulator.
    std::vector<char *> ramParts;
    std::unique_ptr<VerilatedContext> contextp;
    unsigned cycle = 0;

    /// Convert a simulation address to a host address
    char *getRAMPtr(uint64_t addr);

    void setRAMByteTaint(uint64_t addr, bool taint);

    // Taints the entire align-byte aligned word that this address is a part of
    void setRAMWordTaint(uint64_t addr, size_t align, bool taint);

    [[nodiscard]] uint64_t &getRegister(unsigned index);

    void writeToMemory(uint64_t addr, std::string_view data);
};
