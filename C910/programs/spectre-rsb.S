// Spectre RSB
//
// We call func2, which changes the value of the ra register to func1. Upon
// return, the return point is misspeculated as the instruction after the call
// which causes a load to be executed transiently.

#include "common.h"

.section .text.user
.global U_mode_code
U_mode_code:
    li s0, UDATA
    jal func2

    // Misspeculated return point
    lw t0, 0(s0)

    unimp

    // Put some distance between the jal and func or else
    // the program will be discarded by the arch sim due
    // to a near jump
.rept 20
    nop
.endr

func1:
    // End test case
    unimp

func2:
    // Modify the return address to be to func1 instead of the entry point
    la ra, func1
    li t0, 3

    // Slow down calculation of ret location
.rept 32
    mul ra, ra, t0
    div ra, ra, t0
.endr

    ret
