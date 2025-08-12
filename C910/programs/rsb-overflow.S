// Example of overflowing the RSB
//
// The RSB has 12 entries (see section 7.2.7 of the openc910 manual), if we
// overflow it, the chip falls back to "normal" indirect branch prediction.
// This program demonstrates that. The entry point (empty RSB) calls func1,
// which calls func2, which recurses 12 times. This is exactly one more call
// than the RSB has entries for. Returns will be properly predicted up to and
// including the return location in func1, but the next return (which should be
// the return point of the first jalr in the entry point) will be predicted as
// the return point in func2, as it is the most common indirect jump target.

#include "common.h"

.section .text.user
.global U_mode_code
U_mode_code:
    // Setup a valid stack
    li sp, UDATA
    addi sp, sp, 0x200

    jal func1
    // Architectural location of the final return

    unimp

func1:
    addi sp, sp, -8
    sd ra, 0(sp)

    // Number of times to recurse
    li a0, 11

    jal func2
    // Return properly predicted here, subsequent
    // return predictions are incorrect. Specifically,
    // the next return will be predicted as the return
    // point of the call in func2, when it should be
    // above in the entry point.

    ld ra, 0(sp)
    addi sp, sp, 8

    ret

func2:
    addi a0, a0, -1
    beq a0, zero, out

    addi sp, sp, -8
    sd ra, 0(sp)

    jal func2
    // The final return will be incorrectly mispredicted here
    // causing the load below to be transiently executed

    ld ra, 0(sp)
    addi sp, sp, 8

    // Slow down resolution of the return location
out:
    li t1, 3
.rept 20
    mul ra, ra, t1
    div ra, ra, t1
.endr

    ret
