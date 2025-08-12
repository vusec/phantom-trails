#pragma once

// Returns a pointer to one of the char * arrays that represent the RAM.
#define RAMREF(NUM)                                                                                 \
    reinterpret_cast<char *>(                                                                       \
        top->vlSymsp->TOP                                                                           \
            .top__DOT__x_soc__DOT__x_axi_slave128__DOT__x_f_spsram_large__DOT__ram##NUM##__DOT__mem \
            .data())

// The number of bytes in each RAM block. Note that there are several RAM blocks
// so the total memory is a multiple of this.
#define RAM_PART_SIZE 2097152U

#define NUM_RAM_PARTS 15
#define TOTAL_RAM_SIZE (RAM_PART_SIZE * NUM_RAM_PARTS)

// Ensure NUM RAM_PARTS is kept in sync this array below
#define RAMPARTS                                                                                   \
    {                                                                                              \
        RAMREF(0),  RAMREF(1),  RAMREF(2),  RAMREF(3),  RAMREF(4),  RAMREF(5),                     \
        RAMREF(6),  RAMREF(7),  RAMREF(8),  RAMREF(9),  RAMREF(10), RAMREF(11),                    \
        RAMREF(12), RAMREF(13), RAMREF(14), RAMREF(15),                                            \
    };

#define WARMUP_CYCLES 4194

// Value of a given physical register
#define REG(NUM)                                                                                   \
    top->rootp                                                                                     \
        ->top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_idu_top__DOT__x_ct_idu_rf_prf_pregfile__DOT__x_ct_idu_rf_prf_preg##NUM##__DOT__reg_dout

// Numbers of registers in the physical register file.
#define REGFILE_SIZE 96

// Flush signals
#define FLUSH_EXPT                                                                                 \
    sim->top->rootp                                                                                \
        ->top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_rtu_top__DOT__x_ct_rtu_retire__DOT__flush_expt

#define FLUSH_ERET                                                                                 \
    sim->top->rootp                                                                                \
        ->top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_rtu_top__DOT__x_ct_rtu_retire__DOT__flush_eret

// The flush_spec_fail bit (ct_rtu_retire.v:652) is raised for _both_ store/load
// and load/load misorderings. Only the former of these is relevant to us from
// a security perspective. We therefore use wmb_ce_spec_fail in the LSU, which
// is raised only when the currently retiring store has been detected as
// misordered with a subsequent load.
#define FLUSH_SPEC_FAIL \
    sim->top->rootp-> \
        top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_lsu_top__DOT__wmb_ce_spec_fail

#define FLUSH_MISPRED_COND                                                                         \
    sim->top->rootp                                                                                \
        ->top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_rtu_top__DOT__x_ct_rtu_retire__DOT__retire_hpcp_inst0_bht_mispred

// The retire_hpcp_inst0_jmp_mispred signal deliberately ignores return
// mispredictions (see ct_rtu_retire.v:1472). We therefore use
// rob_retire_inst0_jmp_mispred instead, which includes both returns and
// "normal" indirect jumps. This line can be spuriously asserted, so we
// and retire_retire_inst0_vld such that we only consider it when a flush
// is occurring (i.e., when the flushing instruction retires).
//
// We use another line(INST_PRET) that is asserted if the mispredicted branch is
// a return to classify vulnerabilities as spectrev2 or spectreRSB.
#define FLUSH_MISPRED_INDIR \
    sim->top->rootp-> \
        top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_rtu_top__DOT__x_ct_rtu_rob__DOT__x_ct_rtu_rob_rt__DOT__retire_retire_inst0_vld && \
    sim->top->rootp \
        ->top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_rtu_top__DOT__rob_retire_inst0_jmp_mispred

#define INST_PRET \
    sim->top->rootp-> \
        top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core__DOT__x_ct_rtu_top__DOT__rob_retire_inst0_pret
