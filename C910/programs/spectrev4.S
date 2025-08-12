#include "common.h"

.section .text.user
.global U_mode_code
U_mode_code:
    li s0, UDATA
    li t0, 0x20
    sh t0, 0(s0)

attack:
    mv t2, s0
    // Slow down computation of store address.
    li t1, 6
.rept 42
    mul t2, t2, t1
    div t2, t2, t1
.endr

    // Set memory at s0 to 0x10, this is the architectural value the load below will get
    li t1, 0x10
    sh t1, 0(t2)

    // Load from s0, reodered before the store, 0xdeadbeef from the first store
    // will get forwarded to this load
    lh t0, 0(s0)

    // Use the secret as index. Architecturally this will be 0x10, speculatively
    // this will be 0xEF (low byte of 0xdeadbeef)
    andi t0, t0, 0xFF
    add t0, t0, s0

    // Second load: leaks the secret
    ld t1, 703(t0)

    nop
    nop
    nop
    nop

    // Illegal instruction: end of test case.
    unimp
