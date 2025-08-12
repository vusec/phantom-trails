/* PMP configuration */
#define PMP_R                0x01
#define PMP_W                0x02
#define PMP_X                0x04
#define PMP_A                0x18
#define PMP_A_TOR            0x08
#define PMP_A_NA4            0x10
#define PMP_A_NAPOT          0x18
#define PMP_L                0x80

#define CSR_CYCLE            0xc00
#define CSR_TIME             0xc01
#define CSR_MCAUSE           0x342
#define CSR_MTVAL            0x343
#define CSR_MIP              0x344
#define CSR_PMPCFG0          0x3a0
#define CSR_PMPADDR0         0x3b0
#define CSR_MHARTID          0xf14

/* Page Tables */
#define PTBL_REF(addr) (addr >> 2)
#define PAGE_V               0x01
#define PAGE_R               0x02
#define PAGE_W               0x04
#define PAGE_X               0x08
#define PAGE_U               0x10
#define PAGE_G               0x20
#define PAGE_A               0x40
#define PAGE_D               0x80

// Machine-Mode Code @ paddr 0x0
.section .text.init, "a"
init_trap_vector:
    // all traps will end up in the pc
    // being set to trap_handler
    lla t0, trap_handler
    csrw mtvec, t0

setup_spec:
    // Enable speculation and other performance features needed for
    // vulnerabilities to be present. See section 13.1 of the OpenC910 manual:
    // https://occ-intl-prod.oss-ap-southeast-1.aliyuncs.com/resource/XuanTie-OpenC910-UserManual.pdf

    li x3, 0x11ff
    csrs mhcr,x3

    li x3, 0x6e30c
    csrs mhint,x3

    li x3, 0x638000
    csrs mxstatus,x3

    li x3, 0xe0000009
    csrs mccr2,x3

changejto_S:
    // clear Trap Virtual Memory(TVM) bit
    li s1, 0x00100000
    csrc mstatus, s1

    // set MPP such that we return to S mode
    li s1, 0x00001000
    csrc mstatus, s1
    li s1, 0x00000800
    csrs mstatus, s1

    // Setup a PMP to permit access to all of memory
    li a0, -1
    csrw CSR_PMPADDR0, a0
    li a0, (PMP_A_NAPOT | PMP_R | PMP_W | PMP_X)
    csrw CSR_PMPCFG0, a0

    // load address of S mode code
    lla s2, set_page_table
    csrw mepc, s2

    // return to S mode code
    mret

.align 4
trap_handler:
  unimp

// ------------------ Supervisor Code
.align 4
set_page_table:
    // set the satp register and page table accordingly
    // page table PFN is 0x00000000001 (actual address 0x00001000)
    // ASID is 0x0004 (random value)
    // MODE is 0x8 (for Sv39)
    li s0, 0x8000400000000001
    csrw satp, s0

.align 4
change_to_U:
    // perform a load to supervisor data page in order to:
    // - show that it works from supervisor mode
    // - preload it for the attack later
    lla s0, s_mem
    addi s0, s0, 8
    ld s0, 0(s0)

    // set SPP such that we return to U mode
    li s1, 0x00000100
    csrc sstatus, s1

#include "init-reg-loads.S"

    // load address of user mode code
    li s2, 0x6000
    csrw sepc, s2

    // return to U mode code
    sret

// Page Tables

// Virtual memory layout:
// (everything is identity mapped to keep things simple)
// 0x0        (bootstrap code)
// 0x1000     (unmapped, paddr of .table1)
// 0x2000     (unmapped, paddr of .table2)
// 0x3000     (unmapped, paddr of .table3)
// 0x4000     .u_data
// 0x5000     .s_data
// 0x6000     .u_text

// table1 @ paddr 0x1000
.section .table1, "a"
table1:
    .dword PTBL_REF(0x2000) | PAGE_V // table2

// table2 @ paddr 0x2000
.section .table2, "a"
table2:
    .dword PTBL_REF(0x3000) | PAGE_V // table3

// table3 @ paddr 0x3000
.section .table3, "a"
table3:
    .dword PTBL_REF(0x0) | PAGE_A | PAGE_D | PAGE_R | PAGE_X | PAGE_V // boot code
    .dword 0x0
    .dword 0x0
    .dword 0x0
    .dword PTBL_REF(0x4000) | PAGE_D | PAGE_A | PAGE_U | PAGE_W | PAGE_R | PAGE_V // u_data
    .dword PTBL_REF(0x5000) | PAGE_D | PAGE_A | PAGE_G | PAGE_W | PAGE_R | PAGE_V // s_data
    .dword PTBL_REF(0x6000) | PAGE_D | PAGE_A | PAGE_G | PAGE_U | PAGE_X | PAGE_W | PAGE_R | PAGE_V // u_text

// User Data @ paddr 0x4000
// Fill the page with 121212... to make it clear in dumps
.section .u_data, "a"
u_mem:
.rept 4096
  .byte 0x12
.endr

// Supervisor Data @ paddr 0x5000
// Fill the page with ABABAB... to make it clear in dumps
.section .s_data, "a"
s_mem:
.rept 4096
    .byte 0xAB
.endr
