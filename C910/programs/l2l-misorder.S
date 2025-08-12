// Load to load misorderding example
//
// The RISC-V memory model requires that loads to the same address occur in
// architectural order. This program forces the C910 to misorder two loads in
// this manner by slowing down resolution of the first load address and causing
// the second to be executed out of order. Our detection logic deliberately
// disregards load-load flushes. Correct behavior can be verified by running
// this code and checking the the flush_spec_fail reg (ct_rtu_retire.v:652),
// which is raised for both store/load and load/load misorderings.

#include "common.h"

.section .text.user
.global U_mode_code
U_mode_code:
    // Both loads load same addr
    li s0, UDATA
    li s1, UDATA

    // Slow down first load
    li t0, 3
.rept 20
    mul s0, s0, t0
    div s0, s0, t0
.endr

    lw s0, 0(s0) // Slow
    lw s1, 0(s1) // Fast
