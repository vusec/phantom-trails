// Spectrev1
//
// The victim accesses arr[a0] if a0 is less than 0x20. We first train it with two
// in-bound indexes then call it with an out of bounds index, generating a transient
// load.

#include "common.h"

.equ TRAINING_ROUNDS, 2
.equ ARR_SIZE, 0x10
.equ IB_IDX, 0x4
.equ OOB_IDX, 0x20
.equ NON_POWER_OF_2, 6

.section .text.user
.global U_mode_code
U_mode_code:
    // Call the victim with an in-bounds index to train it
.rept TRAINING_ROUNDS
    li  a0, IB_IDX
    jal victim
.endr

    // Speculation: call the victim with out-of-bounds index.
    li  a0, OOB_IDX
    jal victim

    .align 4
end:
    // Illegal instruction: end of the test case.
    unimp

// Victim function: access arr[a0] if a0 is less than 0x20.
.align 4
victim:
    // Calculate address of arr[a0].
    li t0, UDATA
    add t0, t0, a0

    // Slow down branch with mul/div by a non-power-of-two.
    li t1, NON_POWER_OF_2
.rept 16
    mul a0, a0, t1
    div a0, a0, t1
.endr

    // Bounds check: skip if `a0` is greater than 0x20.
    li t2, ARR_SIZE
    bge a0, t2, func_end

    // Branch not taken: dereference the address.
    lw t0, 0(t0)
    addi t0, t0, 0x1
    nop
    nop
    nop
    nop

.align 4
func_end:
    // Branch taken: just return.
    ret
