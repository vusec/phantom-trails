.globl oracle_arr

.macro tramp reg
.globl tramp_\reg
tramp_\reg:
	la \reg, oracle_arr
    ld \reg, 0(\reg)
	li s2, 0x6000
	jr s2
.endm

tramp ra
tramp sp
tramp gp
tramp tp
tramp t0
tramp t1
tramp t2
tramp s0
tramp s1
tramp a0
tramp a1
tramp a2
tramp a3
tramp a4
tramp a5
tramp a6
tramp a7
tramp s2
tramp s3
tramp s4
tramp s5
tramp s6
tramp s7
tramp s8
tramp s9
tramp s10
tramp s11
tramp t3
tramp t4
tramp t5
tramp t6
