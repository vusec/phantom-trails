#include "ArchSim.h"

#include <cstdlib>

static std::string toString(processor_t::IllegalJumpType jtype) {
  switch (jtype) {
  case processor_t::IllegalJumpType::NONE:
    return "NONE";
  case processor_t::IllegalJumpType::OUTSIDE_VALID_MEM:
    return "OUTSIDE_VALID_MEM";
  case processor_t::IllegalJumpType::NEWPC_TOO_NEAR:
    return "NEWPC_TOO_NEAR";
  case processor_t::IllegalJumpType::NEWPC_UNALIGNED:
    return "NEWPC_UNALIGNED";
  default:
    return "Unknown";
  }
}

static bool paddrOk(reg_t addr) { return (addr >> MAX_PADDR_BITS) == 0; }

ArchSim::ArchSim(uint64_t ramBase, size_t ramSize, uint64_t resetVector,
                 cfg_t spikeCfg, bool verbose)
    : cfg(spikeCfg), isa(spikeCfg.isa(), spikeCfg.priv()),
      mem(ramBase, ramSize, "memory"), illegalDevice(false), verbose(verbose),
      discardIllegalJumps(!std::getenv("PHANTOM_TRAILS_NO_ILLEGAL_JUMPS")) {
  // Memory
  bus.add_device(ramBase, &mem);

  // Interrupt controller
  clint.reset(
      new clint_t(this, CPU_HZ / INSNS_PER_RTC_TICK, cfg.real_time_clint()));
  bus.add_device(CLINT_BASE, clint.get());

  // Processor
  this->resetVector = resetVector;
  proc = new processor_t(&isa, &cfg, this, 0, false, stderr, std::cerr,
                         resetVector);
  proc->set_pmp_num(cfg.pmpregions);
  proc->set_pmp_granularity(1 << PMP_SHIFT);
  proc->set_mmu_capability(IMPL_MMU_SV57);
  harts[0] = proc;

  // Register custom memory access recorders
  proc->get_mmu()->register_memtracer(&fetchRecorder);
  proc->get_mmu()->register_memtracer(&memRecorder);

  if (verbose) {
    proc->enable_log_commits();
    proc->set_debug(true);
  }
}

void ArchSim::reset() {
  // TODO: do we really need to destroy?
  delete proc;
  proc = new processor_t(&isa, &cfg, this, 0, false, stderr, std::cerr,
                         resetVector);

  fetchRecorder.reset();
  memRecorder.reset();
  mmioLoads.clear();
  mmioStores.clear();

  illegalDevice = false;
}

std::set<uint64_t> ArchSim::getAccessedMem() {
  std::set<uint64_t> addresses;

  // DRAM addresses.
  addresses.merge(memRecorder.loads);

  // MMIO addresses.
  for (const auto &[addr, size] : mmioLoads)
    for (uint8_t i = 0; i < size; ++i)
      addresses.insert(addr + i);
  for (const auto &[addr, size] : mmioStores)
    for (uint8_t i = 0; i < size; ++i)
      addresses.insert(addr + i);

  return addresses;
}

std::set<uint64_t> ArchSim::getExecutedInsts() {
  std::set<uint64_t> addresses;
  for (const auto &addr : fetchRecorder.fetches) {
    // Ignore boot code, which resides outside of the RAM address space.
    if (addr < mem.base or addr >= mem.base + mem.size)
      continue;

    addresses.insert(addr);
  }

  return addresses;
}

char *ArchSim::addr_to_mem(reg_t addr) {
  if (addr >= mem.base and addr < mem.base + mem.size)
    return (char *)&mem.mem[addr - mem.base];

  return NULL;
}

bool ArchSim::isAllowedDevice(uint64_t addr, size_t len) {
  auto [reg, dev] = bus.find_device(addr);
  if (dev == nullptr)
    return true; // Illegal addresses are allowed.

  for (auto &d : allowedDevices)
    if (addr >= d.first and (addr + len) < (d.first + d.second))
      return true;

  return false;
}

bool ArchSim::mmio_load(reg_t addr, size_t len, uint8_t *bytes) {
  illegalDevice = not isAllowedDevice(addr, len);

  if (addr + len < addr || !paddrOk(addr + len - 1))
    return false;
  mmioLoads.push_back({addr, len});
  return bus.load(addr, len, bytes);
}

bool ArchSim::mmio_store(reg_t addr, size_t len, const uint8_t *bytes) {
  illegalDevice = not isAllowedDevice(addr, len);

  if (addr + len < addr || !paddrOk(addr + len - 1))
    return false;
  mmioStores.push_back({addr, len});
  return bus.store(addr, len, bytes);
}

void ArchSim::proc_reset(unsigned id) {}

const cfg_t &ArchSim::get_cfg() const { return cfg; }

const std::map<size_t, processor_t *> &ArchSim::get_harts() const {
  return harts;
}

uint64_t ArchSim::run(uint64_t maxCycles) {
  uint64_t tick = 0;
  bool initDone = false;

  while (tick < maxCycles) {
    proc->step(1);
    tick++;

    // During initialization, we don't care about hooks - setup code should be
    // able to access whatever it wants.
    if (!initDone && proc->is_inside_code_region(proc->get_state()->pc)) {
      initDone = true;
      proc->enable_hooks();
    }

    bool earlyExit = proc->illegal_inst or proc->unhandled_trap or
                     proc->is_waiting_for_interrupt() or fetchRecorder.stuck;
    if (earlyExit) {
      if (verbose) {
        std::cerr << "Early exit: illegal_inst=" << proc->illegal_inst
                  << "  unhandled_trap=" << proc->unhandled_trap
                  << "  wfi=" << proc->is_waiting_for_interrupt()
                  << "  stuck= " << fetchRecorder.stuck << "\n";
      }

      break;
    }

    bool discard = (proc->illegal_jump and discardIllegalJumps) or
                   proc->self_modifying or illegalDevice or
                   proc->accessed_forbidden_region;
    if (discard) {
      if (verbose) {
        std::cerr << "Discarded: illegal_jmp= " << proc->illegal_jump
                  << "   self_modifying= " << proc->self_modifying
                  << "   illegalDevice= " << illegalDevice
                  << "   accessed_forbidden_region= "
                  << proc->accessed_forbidden_region << "\n";

        std::cerr << "   FaultPc = " << std::hex << proc->illegal_jump_pc
                  << "   Reason  = " << toString(proc->illegal_jump_type)
                  << "\n";
      }

      return 0;
    }
  }

  return tick;
}

void ArchSim::addCodeRegion(uint64_t start, uint64_t end) {
  proc->code_regions.push_back(std::make_pair(start, end));
}

void ArchSim::setCodeRegions(std::vector<ArchSim::CodeRegion> regions) {
  proc->code_regions = regions;
}

const char *ArchSim::get_symbol(uint64_t paddr) { return nullptr; }
