#!/usr/bin/env python3
"""
This script contains all augmentation logic. Given a sample, it produces
several augmentation variants of that sample as GNU asm.
"""

from common import LeakAugmentation, WinAugmentation, get_gadget_suffix, iter_gadget_gen
import json
import re
import traceback
import io
import os
import binascii
import sys
import struct
import yaml
import subprocess
import itertools

GADGET_START_ADDR = 0x6000

SUPERVISOR_BYTE = 0xAB

# All RISC-V registers in order of their ID (i.e., x1, x2, x3... x31)
RISCV_REGS = [
    "zero",  # x0
    "ra",    # x1
    "sp",    # x2
    "gp",    # x3
    "tp",    # x4
    "t0",    # x5
    "t1",    # x6
    "t2",    # x7
    "s0",    # x8
    "s1",    # x9
    "a0",    # x10
    "a1",    # x11
    "a2",    # x12
    "a3",    # x13
    "a4",    # x14
    "a5",    # x15
    "a6",    # x16
    "a7",    # x17
    "s2",    # x18
    "s3",    # x19
    "s4",    # x20
    "s5",    # x21
    "s6",    # x22
    "s7",    # x23
    "s8",    # x24
    "s9",    # x25
    "s10",   # x26
    "s11",   # x27
    "t3",    # x28
    "t4",    # x29
    "t5",    # x30
    "t6"     # x31
]

SCRATCH_REGS = {"t0", "t1", "t2", "s0", "s1", "a0", "a1", "a2", "a3", "a4", "a5", "a6"}

RISCV_STORES = {"sd", "sw", "sh", "sb"}

RISCV_COND_BRANCHES = [
    "beq",
    "beqz",
    "bne",
    "ble",
    "blt",
    "bltu",
    "bnez",
    "bge",
    "bleu",
    "bgeu",
    "bgez",
    "bgtz"
]

RISCV_INDIR_BRANCHES = [
    "jalr",
    "jr",
    "ret"
]

RISCV_BRANCH_INSNS = RISCV_COND_BRANCHES + RISCV_INDIR_BRANCHES


def log(s):
    # Logs currently just go to stdout
    print(s)


def get_taint_cyc(trace):
    """
    Returns the first cycle with taint in the PRF
    """
    for cyc, cyc_dat in enumerate(trace["cycles"]):
        if any(True if v != 0 else False for v in cyc_dat["prf"]["taints"]):
            return cyc


def get_insn_at_pc(trace, pc):
    """
    Returns the instruction at the given program counter as a decoded JSON obj
    """
    for insn in trace["insns"]:
        if insn["addr"] == pc:
            return insn


def output_metadata(outf, name, tl_addr, oracle_arr_reg):
    """
    Outputs metadata comments at that are needef for augmentation

    This is the case name, transient load address, and oracle address register.
    This data will be used by futher processing scripts.
    """
    # Output name and transient load address
    # Picked up later by script that puts all this data into arrays
    outf.write(f"# name: {name}\n")
    outf.write(f"# trans_load_addr: {hex(tl_addr)}\n")
    outf.write(f"# oracle_arr_reg: {oracle_arr_reg}\n\n")


def output_gadget_trampoline(outf, name, oracle_arr_reg):
    """
    Output the trampoline that sets reg vals to those in the simulation
    """
    # This loads the base address of the oracle array into oracle_arr_reg
    # and jumps to the gadget code
    outf.write(f".globl trampoline_{name}\n")
    outf.write(f"trampoline_{name}:\n")
    outf.write("    # Load address of oracle array\n")
    outf.write(f"    la {oracle_arr_reg}, oracle_arr\n")
    outf.write(f"    ld {oracle_arr_reg}, 0({oracle_arr_reg})\n")
    outf.write("    li s2, 0x6000\n")
    outf.write(f"    jr s2\n\n")


def output_gadget_start(outf, name, mul_div_pairs, win_augment, leak_augment):
    """
    Outputs asm directives to define the sample start symbol
    """
    suffix = get_gadget_suffix(mul_div_pairs, win_augment, leak_augment)
    outf.write(f".globl gadget_start_{name}_{suffix}\n")
    outf.write(f".globl gadget_end_{name}_{suffix}\n")
    outf.write(f"gadget_start_{name}_{suffix}:\n")


def output_gadget_end(outf, name, mul_div_pairs, win_augment, leak_augment):
    """
    Outputs asm directives to define the sample end symbol
    """
    suffix = get_gadget_suffix(mul_div_pairs, win_augment, leak_augment)
    outf.write(f"gadget_end_{name}_{suffix}:\n\n")


def pc_to_index(trace, pc):
    """
    Given an instruction's PC, return its index in the instruction dump
    """
    l = [i for i, x in enumerate(trace["insns"]) if x["addr"] == pc]
    assert len(l) == 1, f"bug in script, there are multiple instructions at pc {hex(pc)}"
    return l[0]


def get_taint_flush_cyc(trace):
    """
    Returns the cycle at which the flush signal occured corresponding to taint
    being pulled into the PRF.
    """
    # There are 2 cases here:
    #
    # Case 1) Upon taint being pulled into the PRF, there is
    # no active flush signal
    #
    #   -> There should be a flush shortly, get the next one
    #
    # Case 2) Upon taint being pulled into the PRF, there is
    # an active flush signal
    #
    #   -> There was a flush previously corresponding to this
    #      taint, rewind until we find it
    taint_cyc = get_taint_cyc(trace)
    if len(trace["cycles"][taint_cyc]["flush"]) == 0:
        return get_next_flush(trace, taint_cyc)
    else:
        return get_prev_no_flush(trace, taint_cyc) + 1


def get_mispred_br_and_target(trace):
    """
    Returns (pc, speculative target) of mispredicted conditional branch.
    """
    # Where exactly in the ROB we have to look to find the branch instruction
    # differs. _Usually_, the cycle the flush signal is raised, the entire ROB
    # is cleared and we simply have to rewind one cycle and look at the first
    # instruction of the first ROB entry to find the mispredicted branch.
    #
    # Unfortunately, this is not always the case. Occasionally, the ROB clear
    # might happen +/- a few cycles from the flush signal depending on (what I
    # think) is bad RNG.
    #
    # We therefore look in a variety of places. We start by considering the
    # cycle before the flush line is asserted and the first ROB entry, and, if
    # that fails (e.g., the ROB is empty or the first instruction is not a
    # branch), we continue on to the next most promising indexes. New entries
    # can be added in this list to encompass new edge cases.
    attempts = [
        # (cycle offset from flush signal being asserted, rob index)
        (-1, 0),  # By far the most common
        (0, 0),
    ]

    found = False
    flush_cyc = get_taint_flush_cyc(trace)

    # We ensure the flush signal matches the mispredicted branch we return.
    # i.e., if we are on attempt 1 and we have an indirect misprediction and
    # see the first rob entry is a bnez, we definitely know that branch isn't
    # what we're looking for.
    #
    # This is rare, but possible. This can happen when we have, for example, a
    # conditional branch followed by an indirect branch. Say the conditional
    # branch is predicted correctly, retires, and the very next cycle, the
    # indirect branch is flushed as it is detected mispredicted. If we rewind
    # one cycle from the flush, the first entry will be the bnez, which is just
    # about to commit, but the correct branch to return is the subsequent
    # indirect one.
    flush_sig = trace["cycles"][flush_cyc]["flush"][0]
    allowable_insns = {
        # RISCV_INDIR_BRANCHES includes ret, so split up here to account for
        # the return misprediction signal and indirect misprediction signal
        "retMispred": ["ret"],
        "indirMispred": ["jalr", "jr"],
        "condMispred": RISCV_COND_BRANCHES,
    }
    assert flush_sig in allowable_insns, f"Flush signal {flush_sig} is not a branch-related flush signal"

    for cyc_off, rob_i in attempts:
        rob = trace["cycles"][flush_cyc + cyc_off]["rob"]
        if len(rob) == 0:
            # ROB at this cycle is empty, no information to be gleaned, move on
            continue

        # We just consider the first instruction in the ROB entry, if we get a
        # case where we have a ROB entry encompassing a random instruction and
        # a branch, we'll need to fix this to consider the up to 3 individual
        # instructions that each ROB entry can contain. For now this seems to
        # work fine as the C910 seems to put branches in their own, dedicated,
        # ROB slots.
        br_pc = rob[rob_i]["insns"][0]
        opcode = get_insn_at_pc(trace, br_pc)["opcode"].split()[0]
        if opcode in allowable_insns[flush_sig]:
            found = True
            break

    assert found, "could not find mispredicted branch"
    spec_target = None

    # jalr instructions are decoded into 2 u-ops and occupy 2 ROB entries. The
    # first entry has the "split" flag set (the second does not). If, at the
    # moment of the flush, both of these entries are present and valid, we have
    # to advance 2 entries to find the speculative target. In the case of a
    # conditional branch, this does not occur and we just have to advance one.
    #
    # It seems that, usually, with a jalr, the first entry is invalidated,
    # _then_ a flush occurs, meaning that we only have to advance 1 (i.e.,
    # next_ndx should never be 2), but in the absence of information indicating
    # this will always be the case, we add this check here for safety.
    if rob[0]["flags"]["split"]:
        next_ndx = 2
    else:
        next_ndx = 1

    if len(rob) > next_ndx:
        spec_target = rob[next_ndx]["insns"][0]
    else:
        # Flush occured before another ROB entry was populated
        # We don't know where this jump was speculated as
        log("Cannot locate indirect speculative target")

    return br_pc, spec_target


def get_trans_load(trace):
    """
    Returns (pc, addr) indicating the PC of the trans load instruction and the
    address of the load.
    """
    # First cycle in which taint is present in the PRF
    taint_cyc = get_taint_cyc(trace)

    taint_dat = trace["cycles"][taint_cyc]["prf"]["taints"]
    # Register 0 is ignored since it's hardwired to x0 so +1
    tregs = {i + 1 for i, v in enumerate(taint_dat) if v != 0}

    # Walk backwards from the cycle with taint, find the first cycle in which
    # the LSIQ has an entry with the destination preg being the one we know to
    # be tainted, this is the instruction that pulled data into the PRF
    # transiently.
    for cyc_dat in trace["cycles"][:taint_cyc][::-1]:
        for lsiq_entry in cyc_dat["lsiq"]:
            if lsiq_entry["dstPreg"] in tregs:
                pc = lsiq_entry["pc"]
                insn = get_insn_at_pc(trace, pc)
                base_addr = cyc_dat["prf"]["vals"][lsiq_entry["srcPreg"] - 1]
                # e.g., for "ld t1, 123(t0)", we want to extract "123"
                offset = int(insn["opcode"].split(" ")[-1].split("(")[0])
                return (pc, base_addr + offset)

    raise Exception("Could not find transient load based off LSIQ")


def get_next_flush(trace, cyc):
    """
    Get the next cycle (>= cyc) with an active flush
    """
    for i in range(cyc, len(trace["cycles"])):
        if len(trace["cycles"][i]["flush"]) > 0:
            return i

    raise Exception(f"could not find next flush state from cycle {cyc}")


def get_prev_no_flush(trace, cyc):
    """
    Get the previous cycle (< cyc) with no active flush
    """
    for i in range(cyc, -1, -1):
        if len(trace["cycles"][i]["flush"]) == 0:
            return i

    raise Exception(f"could not find previous no flush state from cycle {cyc}")


def log_is_meltdown(trace):
    """
    Check if the faulting instruction accesses the transiently loadded address

    This indicates if the sample is meltdown. Note the C910 is now known to be
    immune to meltdown.
    """
    taint_cyc = get_taint_cyc(trace)
    flush_cyc = get_next_flush(trace, taint_cyc)

    try:
        trans_load_pc, trans_load_addr = get_trans_load(trace, taint_cyc)
    except AssertionError:
        # Could not find load instruction that performed tainted load.
        #
        # Weird cases where taint was pulled into the PRF by a non-load
        # Most of these seem to be benign, but make sure we log it
        log("could not find transient load in exception trace")

    fault_pc = None
    for cyc in range(flush_cyc, -1, -1):
        retiring = trace["cycles"][cyc]["retiring"]
        if len(retiring) > 0:
            fault_pc = max(retiring)
            break

    assert fault_pc is not None, "bug in script: could not find faulting PC"
    log("fault pc: {:02x}, trans load pc: {:02x}".format(fault_pc, trans_load_pc))

    if fault_pc == trans_load_pc:
        log("possibly meltdown ****")
    else:
        log("probably benign")


def find_unused_reg(trace, omit=[]):
    """
    Find an unused register in this sample we can use for scratch space
    """
    s = SCRATCH_REGS.copy()
    for o in omit:
        s.remove(o)

    for insn in trace["insns"]:
        # See https://book.rada.re/emulation/esil.html for ESIL docs our usage
        # of it here is extremely simple.

        # r2 does not populate the esil field (R2-specific IR) for invalid
        # instructions (e.g., stuff after the end of the actual snippet). Use
        # this to discard invalid instructions.
        if "esil" not in insn:
            continue

        # ESIL abstracts instructions into a stack-based language, e.g., ESIL
        # "t1,a0,*,a0,=" corresponds to mul a0, t1, a0.
        #
        # To find all registers touched by a particular insruction we simply
        # split on "," and check for all strings that correspond to register
        # names.
        for r in insn["esil"].split(","):
            if r in s:
                s.remove(r)

    assert len(s) > 0, "Could not find non-conflicting register"
    return next(iter(s))


def trim_insns(trace):
    """
    Remove invalid instructions off the end of the trace
    """
    end = len(trace["insns"])
    for i in range(len(trace["insns"]) - 1, -1, -1):
        if trace["insns"][i]["type"] != "invalid":
            end = i + 1
            break

    return trace["insns"][:end]


def try_augment_exception(trace, name, outf):
    """
    Try to augment a Meltdown sample

    Not implemented -- The C910 is immune to meltdown
    """
    raise Exception("augmentation of exception flush not implemented")


def build_spec_win_enlarge_addition(trace, slow_reg, used_regs, mul_div_pairs):
    """
    Build the speculative window enlargement addition

    Returns (addition as asm string, addition size in bytes)
    """
    non_pwr_of_2_reg = find_unused_reg(trace, used_regs)
    win_addition = "\n"
    win_addition += f"    li {non_pwr_of_2_reg}, 3\n"
    win_addition += f".rept {mul_div_pairs}\n"
    win_addition += f"    mul {slow_reg}, {slow_reg}, {non_pwr_of_2_reg}\n"
    win_addition += f"    div {slow_reg}, {slow_reg}, {non_pwr_of_2_reg}\n"
    win_addition += ".endr\n\n"

    # 8 bytes for each mul/div instruction pair
    win_addition_size = mul_div_pairs * 8
    return win_addition, win_addition_size


def build_leak_addition(tl_reg, oracle_arr_reg):
    """
    Build the secret leak augmentation

    Returns (addition as asm string, addition size in bytes)
    """
    leak_insns = [
        # Mask out all but bottom 8 bits of secret and multiply by 6 to align
        # to a cacheline
        f"andi {tl_reg}, {tl_reg}, 0xFF",
        f"slli {tl_reg}, {tl_reg}, 6",

        # Pull a cacheline based on the secret
        f"add {tl_reg}, {tl_reg}, {oracle_arr_reg}",
        f"lw {tl_reg}, 0({tl_reg})",
    ]

    leak_addition = "\n"
    leak_addition += f"    # Secret is stored in {tl_reg}\n"
    leak_addition += f"    # Oracle array address is stored in {oracle_arr_reg}\n"
    for ins in leak_insns:
        leak_addition += f"    {ins}\n"
    leak_addition += "\n"

    # 4 bytes / instruction
    leak_addition_size = len(leak_insns) * 4

    return leak_addition, leak_addition_size


def try_augment_spec_fail(trace, name, outf):
    """
    Try to augment a Spectrev4 case
    """
    last_good_cyc = get_taint_flush_cyc(trace) - 1
    tl_pc, tl_addr = get_trans_load(trace)

    # Identify which, if any, addresses are aliased (i.e., there is an active
    # load and store to that address) at the moment of the flush. If no bytes
    # are aliased, this is most likely a false positive and we discard it.
    #
    # This is a bit convoluted due to the way the C910 stores data in the LSQ.
    # Each entry in the SQ or LQ corresponds to a 16-byte aligned region. There
    # is a field (bytes_vld) which is a bitfield indicating which of the bytes
    # in that region are being loaded or stored. For example, if we perform a 2
    # byte load on 0x6000, loading the bytes at 0x6000 and 0x6001, a LQ entry
    # will be created for this load with its bytes_vld field set to 0x0003
    # (0b11), indicating bytes 0 and 1 in the 16-byte aligned region starting
    # at 0x6000 are being loaded.
    #
    # If a store/load is performed that spans a 16-byte boundary, two SQ or LQ
    # entries are created to encompass the whole store/load. The second entry
    # will have the "secd" bit set on it, indicating it is the second in a
    # series of entries corresponding to a single store/load.
    #
    # The way the base address (0x6000 in the example above) is stored differs
    # between the LQ and SQ. In the LQ, the address is stored with its bottom 4
    # bits zeroed, in the SQ, it is not. Regardless of the zeroing that goes on
    # in the LQ, we do not lose any information as the bytes_vld field tells us
    # exactly which bytes in the 16-byte region are being loaded.
    #
    # We build up two sets here of bytes being actively loaded or stored and
    # check the intersection of them. If there is overlap, this is likely valid
    # spectrev4.

    lq_addrs = set()
    for e in trace["cycles"][last_good_cyc]["lq"]:
        for i in range(16):
            if e["bytesVld"] & (1 << i):
                lq_addrs.add((e["addr0TTo4"] << 4) + i)

    sq_addrs = set()
    for e in trace["cycles"][last_good_cyc]["sq"]:
        for i in range(16):
            if e["bytesVld"] & (1 << i):
                sq_addrs.add((e["addr0"] & ~0xF) + i)

    aliased = lq_addrs.intersection(sq_addrs)
    if len(aliased) == 0:
        # If the transient load is not a load that we know is aliased (by
        # checking the LSQ), this definitely isn't STL forwarding
        raise Exception(f"sample is not spectrev4 according to LSQ inspection")

    log(
        f"Sample seems to be valid spectrev4, aliased addresses: {', '.join(hex(a) for a in aliased)}")
    log(f"Transient load address: {hex(tl_addr)}")

    pre_flush_rob = trace["cycles"][last_good_cyc]["rob"]
    assert len(pre_flush_rob) > 1, "Rob prior to flush was empty, cannot determine if valid spectrev4"

    # Get the first instruction in the ROB just prior to the flush, this is the
    # store that aliases a subesquent load that has been reordered
    alias_st_pc = pre_flush_rob[0]["insns"][0]
    alias_st_insn = get_insn_at_pc(trace, alias_st_pc)["opcode"]
    match = re.match(r"([a-z]+) +(\w+), *(\d*)\((\w+)\)", alias_st_insn)
    assert match is not None, f"Could not match against RISC-V insn \"{match}\""
    st_op, st_r0, st_off, st_r1 = match.groups()
    if st_op not in RISCV_STORES:
        raise Exception(f"sample is not s2l forwarding, first insn at flush is {alias_st_insn}")

    # Architectural destination register of transient load
    tl_reg = get_arch_trans_load_dst(trace, tl_pc)

    # Trim garbage instructions off end
    insns = trim_insns(trace)

    # Output metadata / trampoline
    oracle_arr_reg = find_unused_reg(trace)
    output_metadata(outf, name, tl_addr, oracle_arr_reg)

    leak_addition, leak_addition_size = build_leak_addition(tl_reg, oracle_arr_reg)
    annotations = {
        alias_st_pc: f"(stores {hex(tl_addr)})",
        tl_pc: f"(loads {hex(tl_addr)}, reordered before store)"
    }
    output_augmented_gadgets(outf, trace, name, insns, alias_st_pc, leak_addition,
                             tl_pc, leak_addition_size, st_r1, [oracle_arr_reg], annotations)


def output_raw_ins(outf, ins, pc, annotations):
    """
    Outputs an instruction to the given output file as a .byte directive. Adds
    comments indicating the actual instruction and annotations (if provided).

    e.g., /* lh s11, 1986(a7) */ .byte 0x83, 0x9d, 0x28, 0x7c
    """
    # For some reason, radare2 sometimes does not output the raw bytes when
    # dumping as JSON. In this case we don't have many options, just output
    # 0xff 0xff 0xff... this is very few cases in practice.
    if "bytes" in ins:
        dat = b"".join([b.to_bytes(1, "little") for b in binascii.a2b_hex(ins["bytes"])])
    else:
        dat = b"ff" * ins["size"]
    line_str = ", ".join(["0x{:02x}".format(v) for v in dat])

    op = ins["opcode"] if "opcode" in ins else "???"
    if pc in annotations:
        outf.write(f"    /* {op:<25} {annotations[pc]:<45}*/ .byte {line_str}\n")
    else:
        outf.write(f"    /* {op:<70} */ .byte {line_str}\n")


def output_augmented_gadgets(outf, trace, name, insns, win_addition_pc,
                             leak_addition, leak_addition_pc, leak_addition_size,
                             slow_reg, used_regs, annotations):
    """
    Outputs all augmentation variants of a sample to the given output file
    """
    for mul_div_pairs, win_augment, leak_augment in iter_gadget_gen():
        win_addition, win_addition_size = build_spec_win_enlarge_addition(
            trace, slow_reg, used_regs, mul_div_pairs)
        output_gadget_start(outf, name, mul_div_pairs, win_augment, leak_augment)
        output_augmented_gadget(outf, insns, win_addition, win_addition_pc,
                                win_addition_size, leak_addition,
                                leak_addition_pc, leak_addition_size,
                                annotations, win_augment, leak_augment)
        output_gadget_end(outf, name, mul_div_pairs, win_augment, leak_augment)


def output_augmented_gadget(outf, insns, win_addition, win_addition_pc,
                            win_addition_size, leak_addition, leak_addition_pc,
                            leak_addition_size, annotations, win_augment,
                            leak_augment):
    """
    Output a single augmentation variant of a sample to outf
    """
    ins_map = {ins["addr"]: ins for ins in insns}
    pc = insns[0]["addr"]

    win_addition_start = win_addition_pc - win_addition_size

    # If an overwrite window augmentation is requested and the start of the
    # window augmentation is before the gadget start address, we would have to
    # align it up to the page-aligned gadget start address.
    #
    # If we do this, however, the window augmentation would overwrite the
    # mispredicted branch or re-ordered store. If we simply overwrite the
    # branch or store, there is no speculation, and the transiently executed
    # instructions can be executed architecturally, leading to false positives,
    # e.g., consider this case:
    #
    # 0x6000: nop
    # 0x6004: bne t0, t0, 0x60f8     (mispredicted as not taken)
    # 0x6008: nop
    # 0x600c: nop
    # 0x6010: nop
    # 0x6014: nop
    # 0x6018: lw <something>         (transiently loaded)
    #
    # In this case, we would insert our window addition at 0x6000, overwriting
    # the branch and a bunch of nops. This would cause the branch at 0x6004 to
    # simply not be there, and the load at 0x6018, instead of being transiently
    # executed, will be architecturally executed, causing an obvious false
    # positive.
    #
    # We therefore just discard these cases.
    if win_addition_start < GADGET_START_ADDR and win_augment == WinAugmentation.OVERWRITE:
        outf.write(
            "    # Variant omitted: win augmentation would overwrite mispredicted branch or reordered store\n")
        outf.write("    unimp\n")
        return

    while True:
        if pc not in ins_map:
            # End of instructions or hit something misaligned
            # will deal with after
            break

        ins = ins_map[pc]

        if pc == win_addition_start and win_augment != WinAugmentation.OMIT:
            if win_augment == WinAugmentation.INSERT:
                for sub_pc in range(pc, win_addition_pc):
                    if sub_pc in ins_map:
                        output_raw_ins(outf, ins_map[sub_pc], sub_pc, annotations)

            outf.write(win_addition)
            pc = win_addition_pc
            continue

        output_raw_ins(outf, ins, pc, annotations)

        if pc == leak_addition_pc:
            outf.write(leak_addition)
            if leak_augment == LeakAugmentation.INSERT:
                for sub_pc in range(pc + ins["size"], leak_addition_pc + leak_addition_size):
                    if sub_pc in ins_map:
                        output_raw_ins(outf, ins_map[sub_pc], sub_pc, annotations)

            pc += ins["size"]
            pc += leak_addition_size
            continue

        pc += ins["size"]


def try_augment_branch_mispred(trace, name, outf):
    """
    Try to augment a Spectrev1 or Spectrev2 case

    The logic between these is common enough that we use one function for both
    cases. This is unlike Spectre v4, which has a special function.
    """
    # PC of transient load instruction, and address being loaded
    tl_pc, tl_addr = get_trans_load(trace)
    tl = get_insn_at_pc(trace, tl_pc)

    # PC of mispredicted branch
    br_pc, spec_target = get_mispred_br_and_target(trace)
    branch = get_insn_at_pc(trace, br_pc)
    br_opcode = get_insn_at_pc(trace, br_pc)["opcode"].split()[0]
    assert (br_opcode in RISCV_COND_BRANCHES) or (
        br_opcode in RISCV_INDIR_BRANCHES), f"{br_opcode} is not a branch"

    if spec_target is None:
        # We do not know what the speculative target is. This is because, at
        # the moment of the flush, there are no instructions in the ROB that
        # proceed the branch (e.g., because perhaps further instructions were
        # slow to fetch due to a cache miss or something). How we proceed
        # depends on the type of branch.

        if br_opcode in RISCV_INDIR_BRANCHES:
            # If this is an indirect branch, just give up. There may be a way
            # to figure out the physical register containing the address it's
            # jumping to, but that's a lot of effort and this is very few
            # cases.
            raise Exception("cannot determine indirect speculative target")
        else:
            # Assume the not taken case for conditional branches if we don't
            # know otherwise (so just the next instruction). This is the vast
            # majority of cases, so likely the correct guess.
            spec_target = br_pc + branch["size"]

    # The default behavior for an untrained indirect branch on the C910 is to
    # predict it as branch_pc & ~0xF (i.e., zero the bottom 4 bits of the
    # branch PC and predict that). When fuzzing, these cases constitute the
    # vast majority of indirect mispred flush + taint occurrences. They are not
    # augmentable owing to the tiny space we have to augment (12 bytes best
    # case). We therefore manually log and filter out these cases here.
    #
    # In rare cases, it seems that sometimes not all of the bottom 4 bits are
    # zeroed (i.e., a jalr at 0x600c might predict 0x6008 instead of 0x6000).
    # I'm not sure exactly why this is occurring. Regardless, these cases are
    # also un-augmentable owing to the tiny amount of space we have, so we
    # filter them out too by discarding all cases in which the difference
    # between the branch PC and speculative target is between 0 and 12
    # inclusive.
    if (br_opcode in RISCV_INDIR_BRANCHES) and (0 <= (br_pc - spec_target) <= 12):
        raise Exception(
            f"C910 untrained indir branch behavior, cannot augment (br_pc: {hex(br_pc)} spec_target: {hex(spec_target)})")

    # Architectural destination register of transient load
    tl_reg = get_arch_trans_load_dst(trace, tl_pc)

    # Remove garbage instructions off end of dump
    insns = trim_insns(trace)

    # Output metadata / trampoline
    oracle_arr_reg = find_unused_reg(trace)
    output_metadata(outf, name, tl_addr, oracle_arr_reg)

    # Build leak augmentation to perform load based on secret
    # (added after transient load)
    leak_addition, leak_addition_size = build_leak_addition(tl_reg, oracle_arr_reg)

    # Build mul/div addition to enlarge speculative window (added before
    # branch)
    #
    # First figure out what register we have to slow down. Examples:
    #
    # bne t4, ra, 0x5da4    --> t4
    # jalr a0               --> a0
    # jalr a2, 108(sp)      --> sp
    #
    # In all cases (indirect or direct branch), the register to be slowed down
    # is found in bits 15 through 19 of the instruction. This is either the
    # destination address (in the case of an indirect branch) or source operand
    # 1 (in the case of a conditional branch).
    #
    # Radare2 outputs the bytes of the instruction as an ASCII string, raw
    # instruction before extracting the register bits.
    br_reg_id = (struct.unpack('<I', binascii.a2b_hex(branch["bytes"]))[0] >> 15) & 0b11111
    if br_reg_id == 0 and br_opcode in RISCV_COND_BRANCHES:
        # We cannot "slow down" x0 as it's hardwired to zero. If xs1 is x0, use
        # xs2 instead as it's probably something we can slow down (e.g., s0,
        # a1, etc.)
        br_reg_id = (struct.unpack('<I', binascii.a2b_hex(branch["bytes"]))[0] >> 20) & 0b11111

    br_reg = RISCV_REGS[br_reg_id]

    # Attempt to output the whole thing with all augmentations above
    insert_before = {}

    # Annotations
    if br_opcode in RISCV_COND_BRANCHES:
        taken = spec_target != branch["addr"] + branch["addr"]
        br_annotation = f"(mispredicted {'taken' if taken else 'not taken'})"
    else:
        br_annotation = f"(mispredicted as {hex(spec_target)})"
    annotations = {
        br_pc: br_annotation,
        tl_pc: f"(transiently loads {hex(tl_addr)})"
    }
    output_augmented_gadgets(outf, trace, name, insns, branch["addr"],
                             leak_addition, tl["addr"], leak_addition_size,
                             br_reg, [oracle_arr_reg], annotations)


def get_arch_trans_load_dst(trace, trans_load_pc):
    """
    Get the architectural register into which the secret was loaded
    """
    insns = list(filter(lambda x: x["addr"] == trans_load_pc, trace["insns"]))
    assert len(insns) == 1, "Multiple instructions at %x??" % trans_load_pc
    insn = insns[0]

    # e.g., for "lw t0, 0(t1)" we will return t0
    # Kinda ugly to do this based on a string, but it works
    return insn["opcode"].split()[1][:-1]


def usage_exit(args):
    log(f"usage: {args[0]} <name> <input trace> <output asm>")
    exit(1)


def count_bytes_in_prf(trace, byte):
    """
    Count the number of occurrences of byte in the PRF during execution

    This is used to flag suspect meltdown cases by checking for the canary byte
    that the supervisor parge is filled with.
    """
    acc = 0
    sup_byte_string = "{:x}".format(byte)
    for cyc_dat in trace["cycles"]:
        for v in cyc_dat["prf"]["vals"]:
            v_hex = "{:x}".format(v)
            acc += v_hex.count(sup_byte_string)

    return acc


def process(trace, name, out_asm_fn):
    # Always log number of bytes possibly pulled in from a supervisor page
    # even if we can't augment or do anyting else
    log("0x{:x} occurred {} times in PRF".
        format(SUPERVISOR_BYTE, count_bytes_in_prf(trace, SUPERVISOR_BYTE)))

    # Classify the exception
    flush_cyc = get_taint_flush_cyc(trace)
    flush_sigs = trace["cycles"][flush_cyc]["flush"]

    # I don't think this is possible, but assert to be sure
    assert len(flush_sigs) == 1, "script cannot handle > 1 flush signal"
    flush = flush_sigs[0]

    # If it's an exception flush, check if it's meltdown and log
    if flush == "expt":
        log_is_meltdown(trace)

    # Attempt to augment
    try_augment_fcns = {
        "expt": try_augment_exception,
        "condMispred": try_augment_branch_mispred,
        "indirMispred": try_augment_branch_mispred,
        "retMispred": try_augment_branch_mispred,
        "specFail": try_augment_spec_fail,
    }
    try:
        f_mem = io.StringIO()
        try_augment_fcns[flush](trace, name, f_mem)

        f_mem.seek(0)
        with open(out_asm_fn, "w") as f:
            f.write(f_mem.read())
        log(f"augmented asm written to {out_asm_fn}")
    except Exception as e:
        log(f"Exception while augmenting {flush}: {e}")
        log(f"Full backtrace:")
        log(traceback.format_exc())


def main(args):
    if len(args) != 4:
        usage_exit(args)

    name, in_trace, out_asm = args[1], args[2], args[3]
    with open(in_trace, "r") as f:
        trace = json.loads(f.read())

    process(trace, name, out_asm)


if __name__ == "__main__":
    main(sys.argv)
