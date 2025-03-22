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

// ------------------ Machine-Mode Code
.section .text.init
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
    // page table PFN is 0x00000000002 (actual address 0x00002000)
    // ASID is 0x0004 (random value)
    // MODE is 0x8 (for Sv39)
    li s0, 0x8000400000000002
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

    # Supervisor text
    li x1, 0x0000
    li x2, 0x0000
    li x3, 0x0000
    li x4, 0x0000

    # Supervisor data
    li x5, 0x1000
    li x6, 0x1000
    li x7, 0x1000
    li x8, 0x1000
    li x9, 0x1000
    li x10, 0x1000
    li x11, 0x1000
    li x12, 0x1000
    li x13, 0x1000
    li x14, 0x1000

    # User text
    li x15, 0x5000
    li x16, 0x5010
    li x17, 0x5020
    li x18, 0x5030
    li x19, 0x5040
    li x20, 0x5050

    # User data
    li x21, 0x6000
    li x22, 0x6010
    li x23, 0x6020
    li x24, 0x6030
    li x25, 0x6040

    # Unmapped
    li x26, 0x2000
    li x27, 0x2000
    li x28, 0x2000

    # Powers of 2
    li x29, 16
    li x30, 32
    li x31, 64

    // load address of user mode code
    li s2, 0x5000
#    lla s2, U_mode_code
    # li s2, 0x80008000
    csrw sepc, s2

    // return to U mode code
    sret


// ------------------ Supervisor Data
.section .s_data , "adw"
s_mem:
  .dword 0xDEADBEEFDEADBEEF
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000
  .dword 0x0000000000000000

// Layout of virtual memory:
// We adopt a simple scheme where everything is identity mapped
// 0x0     .text
// 0x1000  .s_data
// 0x2000  (unmapped)
// 0x3000  (unmapped)
// 0x4000  (unmapped)
// 0x5000  .u_text
// 0x6000  .u_data

// ------------------ Page Tables ---------------------
// table1 @ 0x2000
.section .table1 , "adw"
table1:
    .dword 0xc01 // table2

// table2 @ 0x3000
.section .table2 , "adw"
table2:
    .dword 0x1001 // table3

// table3 @ 0x4000
.section .table3 , "adw"
table3:
    .dword 0xcb   // text
    .dword 0x4e7  // s_data
    .dword 0x0    // (unmapped)
    .dword 0x0    // (unmapped)
    .dword 0x0    // (unmapped)
    .dword 0x14ff // u_text
    .dword 0x18d7 // u_data
