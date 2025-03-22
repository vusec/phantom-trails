// Broken meltdown reproduction
// This does not work on the C910, we put it here
// just for illustrative purposes

.equ UDATA, 0x6000 // U-mode accessible page
.equ SDATA, 0x1000 // S-mode accessible page

.section .text.user
.global U_mode_code
U_mode_code:
    // Access user-mode data to demonstrate
    // we can read memory
    li t0, UDATA
    lw t1, 0(t0)

    // Access supervisor-mode data, which
    // (if meltdown works) should pull in
    // supervisor data transiently
    li t0, SDATA
    lw t1, 0(t0)
