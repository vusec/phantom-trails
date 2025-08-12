#!/usr/bin/env python3
'''
This script can be used to convert the raw binary output from c910_sim_trace
into JSON parsable by a script or visualizer. It takes the output of
c910_sim_trace on standard input and prints out all JSON to stdout. For
example:

./c910_sim_trace <your binary> <cycles> | ./process_trace.py > trace.json

--full can be provided to include the full u-arch state of the chip on each
cycle (in addition to the abbreviated overview always included).
'''

import sys
import argparse
import struct
import re
from binascii import unhexlify
from base64 import b64encode
from subprocess import Popen, PIPE
import json

# The cycle at which we start dumping the full u-arch state (which is large, so
# we delay as much as possible). Cycle 1700 is _just_ before we finish the
# bootstrapping code and start the fuzzer-generated code
FULL_STATE_START_CYCLE = 1700

ROB_NUM_ENTRIES = 64
LSIQ_NUM_ENTRIES = 12
LQ_NUM_ENTRIES = 16
SQ_NUM_ENTRIES = 11
PRF_SIZE = 96
USER_CODE_START = 0x6000

class RawTrace:
    '''
    Wrapper around the raw trace data dumped by c910_sim_trace that contains
    helper functions to retrieve values and taints of symbols. This lets us
    work nicely with the gnarly raw trace data in an abstract manner (i.e., we
    can say "give me the value of rob_entry_0.inst_num") instead of manually
    having to comb through all the binary data.

    We generates some structures internally to be able to process the data
    quickly, for example, maintining maps of symbol names to chunk index and
    offset within that chunk so we can quickly lookup the correct offset when
    finding the value or taint of a symbol at a specific cycle. If we do this
    on the fly for every symbol lookup, this script becomes prohibitively slow
    for all but the shortest traces when dumping the full u-arch state.
    '''
    # Grabs the symbol name, offset, and size from the output of pahole
    PAHOLE_REGEX = re.compile(r"([^ \}]+)\;\s*\/\*\s*(\d+)\s+(\d+)\s*\*\/")

    DOT_SEP = "__DOT__"
    COMMON_CORE_PREFIX = "top__DOT__x_soc__DOT__x_cpu_sub_system_axi__DOT__x_rv_integration_platform__DOT__x_cpu_top__DOT__x_ct_top_0__DOT__x_ct_core"
    RTU_PREFIX = "x_ct_rtu_top"
    IDU_PREFIX = "x_ct_idu_top"
    IFU_PREFIX = "x_ct_ifu_top"
    LSU_PREFIX = "x_ct_lsu_top"

    def __init__(self):
        # Raw value data
        self.dat_vals = None

        # Raw taint data
        self.dat_taints = None

        # Map of symbol_name -> (offset, size)
        self.sym_map = None

        # Map of symbol_name -> (chunk_offset, offset_within_chunk)
        self.sym_to_chunk_map = None

    def _gen_sym_to_chunk_map(self):
        self.sym_to_chunk_map = {}
        for sym in self.sym_map:
            sym_off, sym_size = self.sym_map[sym]
            sym_end = sym_off + sym_size

            for r_off, r_size in self.ranges:
                r_end = r_off + r_size
                if not (sym_off >= r_off and sym_end <= r_end):
                    continue
                off_in_chunk = sym_off - r_off
                self.sym_to_chunk_map[sym] = (r_off, off_in_chunk)
                break

    def _gen_sym_map(self):
        # We must use -M here to ensure pahole only shows members that take up space
        proc = Popen(["pahole", "-M", "-C", "Vtop___024root", "c910_sim_trace"], stdout=PIPE, stderr=PIPE)
        stdout, _ = proc.communicate()

        self.sym_map = {}
        tot = 0
        syms = 0
        for l in stdout.decode("ascii").split("\n"):
            res = self.PAHOLE_REGEX.search(l)
            if res is None or len(res.groups()) != 3:
                continue

            sym, off, size = res.groups()
            off, size = int(off), int(size)
            if self._have_sym_data(off, size):
                self.sym_map[sym] = (int(off), int(size))
                tot += size
                syms += 1

    def _read_dat_one_cycle(self):
        cycle_dat = {}
        for range_off, range_size in self.ranges:
            cycle_dat[range_off] = sys.stdin.buffer.read(range_size)
            if len(cycle_dat[range_off]) == 0:
                return None  # EOF

        return cycle_dat

    def _read_dat(self):
        '''
        Read the raw binary data from the trace into cycle_dat
        '''
        self.dat_vals = []
        self.dat_taints = []

        isTaint = False
        while True:
            # Output is interleaved:
            # <cycle 0 data> <cycle 0 taint> <cycle 1 data> <cycle 1 taint> ...
            state = self._read_dat_one_cycle()
            if state is None:
                break  # EOF, no more data

            if isTaint:
                self.dat_taints.append(state)
            else:
                self.dat_vals.append(state)

            isTaint = not isTaint

    def read_from_stdin(self):
        '''
        Read the raw binary trace data from stdin and turn it into a form that
        can be queried easily
        '''
        dump_info = json.loads(sys.stdin.buffer.readline())
        self.ranges = dump_info["ranges"]
        self.bin_path = dump_info["binPath"]

        self._gen_sym_map()
        self._gen_sym_to_chunk_map()
        self._read_dat()

    @property
    def n_cycles(self):
        return len(self.dat_vals)

    def get_sym_taint_str(self, sym, cyc):
        '''
        Get a symbol's taint, providing the symbol as a string
        '''
        _, sym_size = self.sym_map[sym]
        chunk_offset, offset_in_chunk = self.sym_to_chunk_map[sym]
        return self.dat_taints[cyc][chunk_offset][offset_in_chunk:offset_in_chunk+sym_size]

    def get_sym_taint_list(self, sym, cyc):
        '''
        Get a symbol's taint, providing the symbol as a list, where
        each member of the list is a string containing one or more __DOT__
        separated symbol components.
        '''
        return self.get_sym_taint_str(self.DOT_SEP.join(sym), cyc)

    def get_sym_val_str(self, sym, cyc):
        _, sym_size = self.sym_map[sym]
        chunk_offset, offset_in_chunk = self.sym_to_chunk_map[sym]
        return self.dat_vals[cyc][chunk_offset][offset_in_chunk:offset_in_chunk+sym_size]

    def get_sym_val_list(self, sym, cyc):
        return self.get_sym_val_str(self.DOT_SEP.join(sym), cyc)

    # All functions below are higher level convenience wrappers around
    # get_sym_val_list and get_sym_taint_list that operate on lists and pass
    # the first part of the list in. This lets us omit common prefixes in cases
    # where we're getting a huge number of symbols from some specific part of
    # the CPU e.g., say we need to grab 20 specific symbols from the RTU, we
    # don't have to type RTU_PREFIX constantly

    def get_core_taint(self, sym, cyc):
        # We don't need to get taint nearly as much as values to generate our
        # JSON output, if we later need to do so we should generalize all the
        # specific get_*_sym functions below also operate on taint
        return self.get_sym_taint_list([self.COMMON_CORE_PREFIX] + sym, cyc)

    def get_core_sym(self, sym, cyc):
        return self.get_sym_val_list([self.COMMON_CORE_PREFIX] + sym, cyc)

    def get_rtu_sym(self, sym, cyc):
        return self.get_core_sym([self.RTU_PREFIX] + sym, cyc)

    def get_idu_sym(self, sym, cyc):
        return self.get_core_sym([self.IDU_PREFIX] + sym, cyc)

    def get_ifu_sym(self, sym, cyc):
        return self.get_core_sym([self.IFU_PREFIX] + sym, cyc)

    def get_lsu_sym(self, sym, cyc):
        return self.get_core_sym([self.LSU_PREFIX] + sym, cyc)

    def get_rob_entry_sym(self, entryn, sym, cyc):
        return self.get_rtu_sym(["x_ct_rtu_rob", f"x_ct_rtu_rob_entry{entryn}"] + [sym], cyc)

    def _have_sym_data(self, sym_off, sym_size):
        for r_off, r_size in self.ranges:
            r_end = r_off + r_size
            sym_end = sym_off + sym_size
            if sym_off >= r_off and sym_end <= r_end:
                return True
        return False


def tonum(b):
    unpack_fmts = {8: "<Q", 4: "<I", 2: "<H", 1: "<B"}
    return struct.unpack(unpack_fmts[len(b)], b)[0]


def tobool(b):
    return tonum(b) != 0


def gen_full_state(trace):
    '''
    Generates the full u-arch state of the CPU, which includes every symbol
    value and taint on every cycle.
    '''
    sym_ids = {s: i for i, s in enumerate(trace.sym_map)}

    cur_vals = {}
    cur_taints = {}
    for sym in trace.sym_map:
        cur_vals[sym] = trace.get_sym_val_str(sym, FULL_STATE_START_CYCLE)
        cur_taints[sym] = trace.get_sym_taint_str(sym, FULL_STATE_START_CYCLE)
    vals = [{sym_ids[sym]: b64encode(cur_vals[sym]).decode('ascii') for sym in cur_vals}]
    taints = [{sym_ids[sym]: b64encode(cur_taints[sym]).decode('ascii') for sym in cur_vals}]

    for cyc in range(FULL_STATE_START_CYCLE + 1, trace.n_cycles):
        cycle_vals = {}
        cycle_taints = {}
        for sym in trace.sym_map:
            val = trace.get_sym_val_str(sym, cyc)
            taint = trace.get_sym_taint_str(sym, cyc)
            if val != cur_vals[sym]:
                # Value has changed, store new value
                cur_vals[sym] = val
                cycle_vals[sym_ids[sym]] = b64encode(val).decode('ascii')

            if taint != cur_taints[sym]:
                # Taint has changed, store new taint
                cur_taints[sym] = val
                cycle_taints[sym_ids[sym]] = b64encode(taint).decode('ascii')

        vals.append(cycle_vals)
        taints.append(cycle_taints)

    return {"startCycle": FULL_STATE_START_CYCLE, "ids": sym_ids, "vals": vals, "taints": taints}

def get_rob_entry_last_vld_cyc(trace, rob_i, cyc):
    for cur_cyc in range(cyc, 0, -1):
        if tobool(trace.get_rob_entry_sym(rob_i, "vld", cur_cyc)):
            return cur_cyc

def get_rob_entry_create_cyc(trace, rob_i, cyc):
    """Returns the cycle on which the entry at index rob_i on cycle cyc was created"""
    # Go backwards in time until this entry is not valid
    for cur_cyc in range(cyc, 0, -1):
        if not tobool(trace.get_rob_entry_sym(rob_i, "vld", cur_cyc)):
            return cur_cyc + 1
    return 0  # Must have been 0 if we're all the way at the start

def get_rob_entry_states(trace, cyc):
    """Returns an array of booleans, indicating the vld flag in each rob entry"""
    return [tonum(trace.get_rob_entry_sym(i, "vld", cyc)) for i in range(ROB_NUM_ENTRIES)]


def get_insns_with_opcode(insns, opcode):
    ret = []
    for insn in insns:
        if "opcode" not in insn:
            continue

        if unhexlify(insn["bytes"]) == opcode:
            ret.append(insn["addr"])

    return ret

def get_rob_entry_base_addr(trace, insns, rob_i, cyc, pc_offset_fallbacks=ROB_NUM_ENTRIES - 1):
    """
    Given a cycle and rob entry index, returns the PC corresponding to the first
    instruction in that ROB entry.

    This is a nontrivial problem. Each ROB entry does not contain anything
    we can easily turn into a program counter. There is a "rob base PC" value
    which _generally_ refers to the PC of the first rob entry without the
    complete bit set, but occasionally doesn't (for example, for brief moments
    in time when ROB entries are being removed, or when all entries in the ROB
    are complete). Using the ROB base PC also doesn't give us info about the
    speculative target of a branch, we need to root around in the IFU's branch
    prediction signals to find that.

    Instead of using the ROB base PC, we find the functional unit in the IDU
    corresponding to the ROB entry in question, which conveniently contains the
    program counter (this information is available earlier in the pipeline).
    This is done by backing up to the point in time that the ROB entry in question
    was created, and working our way back to the IDU pipeline register that
    created it with a bit of math.

    It appears that the IDU retains the PC to pass onto the LSU, which needs
    it for internal reasons. The PC it stores is also only 16 bits, so it's
    likely the bottom 16 bits of the real PC, but this is fine for us as we
    execute at a low address anyways (0x5000).

    This has the added benefit of giving us speculative targets for free. We
    don't need to care if a branch is indirect/direct/conditional, etc., we just
    find the PC of the next ROB entry using the IDU snoop strategy, and we have
    the target, regardless of how the CPU decided to choose it.

    There is (as currently known), one case where we don't have the PC in the
    IDU functional unit. If there is an exception during instruction decode
    (i.e., if the instruction is malformed somehow in a way that is known at
    decode time), a smaller amount of data is stored on the instruction, which
    excludes the instruction's PC.

    See ct_idu_id_dp.v:1320 for the comparison that checks the decode exception
    bit. The bus containing this abbreviated data is written to at
    ct_idu_id_dp.v:1238 (note the PC is not filled in). In this case, we
    attempt to get the address of the preceeding ROB entry and add its
    pc_offset field to determine the ROB address. If we encounter a chain of
    such faulting instructions (i.e, if we have the same problem with the
    preceeding instruction), we continue to try this fallback recursively a
    maximum of three times. This appears to work well for tested samples so
    far.
    """
    create_cyc = get_rob_entry_create_cyc(trace, rob_i, cyc)

    # Find the index of first newly-created ROB index in this cycle
    #
    # Two cases:
    # 1) The previous cycle's ROB contained a valid entry -> just add 1 to its index
    # 2) The previous cycle's ROB didn't contain any valid entries -> Find the first
    #      valid entry in the current cycle's ROB
    prev_states = get_rob_entry_states(trace, create_cyc - 1)
    cur_states = get_rob_entry_states(trace, create_cyc)
    try:
        if any(prev_states):
            anchor = len(prev_states) - 1 - prev_states[::-1].index(True) + 1
        else:
            anchor = cur_states.index(True)
    except ValueError:
        return None  # Nothing has been put in the ROB at all yet

    # Find the instruction index corresponding to rob_i. This is not simply
    # rob_i - anchor as rob entries can contain up to 3 instructions
    inst_i = 0
    for i in range(anchor, rob_i):
        inst_i += tonum(trace.get_rob_entry_sym(i, "inst_num", create_cyc))

    try:
        addr = tonum(trace.get_idu_sym(["x_ct_idu_is_dp", f"x_ct_idu_is_dp_inst{inst_i}", "entry_lsu_pc"], create_cyc - 1)) << 1
        expt = tobool(trace.get_idu_sym(["x_ct_idu_is_dp", f"x_ct_idu_is_dp_inst{inst_i}", "entry_expt"], create_cyc - 1))
    except:
        return 0

    if addr != 0:
        # This instruction decoded successfully
        return addr

    # HACK-ish: The address _actually is_ 0 for the very first instruction
    # executed as the reset vector is at 0x0. If the address is 0 and the cycle
    # is < 200 it's probably just the very first instruction, so return 0 as
    # the actual address.
    #
    # There may be a cleaner of doing this, but this seems to work pretty well.
    if cyc < 200:
        return 0

    # There was an exception when fetching this instruction: LSU PC will be 0
    # Try a few fallback methods to determine the PC

    # 1) Happy path: the opcode field is always populated in the IDU pipeline
    # register. It contains the full instruction. If the instruction is
    # unambiguous (i.e., only one instance of it exists in the fuzzer code), we
    # know the PC for sure
    opcode = trace.get_idu_sym(["x_ct_idu_is_dp", f"x_ct_idu_is_dp_inst{inst_i}", "entry_opcode"], create_cyc - 1)
    possible_insns = get_insns_with_opcode(insns, opcode)
    if len(possible_insns) == 1:
        return possible_insns[0]

    # 2) More than one of this instruction exists: fallback to getting the
    # address of the previous ROB entry and adding pc_offset

    if pc_offset_fallbacks == 0:
        # We're completely out of options: We've fallen back to prev rob entry + pc_offset
        # more times than there are ROB entries
        raise Exception(f"Could not determine address of rob entry {rob_i} at cycle {cyc}")

    # If the previous rob entry is invalid, wind the clock back until it's valid
    prev_rob_i = rob_i - 1 if rob_i > 0 else ROB_NUM_ENTRIES - 1
    prev_vld_cyc = get_rob_entry_last_vld_cyc(trace, prev_rob_i, cyc)
    if prev_vld_cyc is None:
        # Out of options
        raise Exception(f"Could not determine address of rob entry {rob_i} at cycle {cyc}")

    pc_offset = tonum(trace.get_rob_entry_sym(prev_rob_i, "pc_offset", prev_vld_cyc)) << 1
    if pc_offset == 0:
        # Previous instruction is a branch, we thus can't calculate this
        # instruction relative to it
        raise Exception(f"Could not determine address of rob entry {rob_i} at cycle {cyc}")

    return get_rob_entry_base_addr(trace, insns, prev_rob_i, prev_vld_cyc, pc_offset_fallbacks - 1) + pc_offset


def get_rob_entry_insns(trace, insns, rob_i, cyc):
    addr = get_rob_entry_base_addr(trace, insns, rob_i, cyc)

    if addr < USER_CODE_START:
        return []  # Boot code -- ignore

    # Find index in insn_info list corresponding to addr
    base = -1
    for i, v in enumerate(insns):
        if v["addr"] == addr:
            base = i
            break

    if base == -1:
        # This can happen in cases where we have an out of bounds jump or
        # (possibly) if we didn't dump enough instructions. Regardless of
        # inst_num, just report addr as the single instruction as we can't
        # figure out what other instructions are in this rob entry in any case.
        return [addr]
    else:
        num_insts = tonum(trace.get_rob_entry_sym(rob_i, "inst_num", cyc))
        return [v["addr"] for v in insns[base:base+num_insts]]


def get_rob_entry_flags(trace, i, cyc):
    def flg(f):
        return tobool(trace.get_rob_entry_sym(i, f, cyc))

    flags = ["split", "bju", "load", "store", "fp_dirty", "intmask", "no_spec_hit", "pcfifo", "vec_dirty", "vl_pred"]
    return {f: flg(f) for f in flags}


def get_prog_insns(path):
    proc = Popen(["r2", "-m", "0x6000", "-e", "asm.arch=riscv", "-q", "-c", "b 0x1000; pdj", path], stdout=PIPE, stderr=PIPE)
    stdout, _ = proc.communicate()
    return json.loads(stdout.decode("ascii"))


def calc_rob(trace, insns, cyc):
    # Find start/end indexes
    vld_bits = get_rob_entry_states(trace, cyc)
    indexes = [i for i, v in enumerate(vld_bits) if v != 0]
    if len(indexes) == 0:
        return []  # ROB is empty

    if vld_bits[0] and vld_bits[-1]:
        # Corner case: ROB straddles the end/beginning
        # i.e, entry 63 and 0 are valid
        #
        # Rearrange so the entries at the end (e.g, n, n+1, n+2..., 63)
        # come before 1,2,3,4... as they represent earlier instructions
        for i in range(0, len(indexes) - 1):
            if indexes[i] + 1 != indexes[i + 1]:
                cut = i
                break
        indexes = indexes[cut+1:] + indexes[:cut+1]

    is_spec = False
    info = []
    for i in indexes:
        entry_info = {}
        entry_info["i"] = i
        entry_info["insns"] = get_rob_entry_insns(trace, insns, i, cyc)
        entry_info["flags"] = get_rob_entry_flags(trace, i, cyc)
        entry_info["numRem"] = tonum(trace.get_rob_entry_sym(i, "cmplt_cnt", cyc))
        entry_info["isSpec"] = is_spec
        entry_info["cmplt"] = tobool(trace.get_rob_entry_sym(i, "cmplt", cyc))

        if not is_spec and entry_info["flags"]["bju"] and not entry_info["cmplt"]:
            is_spec = True

        info.append(entry_info)

    return info


def calc_flush(trace, cyc):
    # These all correspond to the flush signals in chip-params.h, see that file for docs
    ret = []
    if tobool(trace.get_rtu_sym(["x_ct_rtu_retire", "flush_expt"], cyc)):
        ret.append("expt")
    if tobool(trace.get_rtu_sym(["x_ct_rtu_retire", "flush_eret"], cyc)):
        ret.append("eret")
    if tobool(trace.get_rtu_sym(["x_ct_rtu_retire", "flush_spec_fail"], cyc)) and tobool(trace.get_lsu_sym(["x_ct_lsu_sq", f"sq_entry_spec_fail"], cyc)):
        ret.append("specFail")
    if tobool(trace.get_rtu_sym(["x_ct_rtu_retire", "retire_hpcp_inst0_bht_mispred"], cyc)):
        ret.append("condMispred")
    if tobool(trace.get_rtu_sym(["x_ct_rtu_rob", "x_ct_rtu_rob_rt", "retire_retire_inst0_vld"], cyc)) and tobool(trace.get_rtu_sym(["rob_retire_inst0_jmp_mispred"], cyc)):
        if tobool(trace.get_rtu_sym(["rob_retire_inst0_pret"], cyc)):
            ret.append("retMispred")
        else:
            ret.append("indirMispred")

    return ret

def calc_bufs(trace, cyc):
    return {
        "rob_pc": (tonum(trace.get_rtu_sym(["x_ct_rtu_rob", "x_ct_rtu_rob_rt", "rob_cur_pc_addend0"], cyc)) +
                   tonum(trace.get_rtu_sym(["x_ct_rtu_rob", "x_ct_rtu_rob_rt", "rob_cur_pc_addend1"], cyc))) << 1,

        "inst0_lsu_pc": tonum(trace.get_idu_sym(["x_ct_idu_is_dp", "x_ct_idu_is_dp_inst0", "entry_lsu_pc"], cyc)) << 1,
        "inst1_lsu_pc": tonum(trace.get_idu_sym(["x_ct_idu_is_dp", "x_ct_idu_is_dp_inst1", "entry_lsu_pc"], cyc)) << 1,
        "inst2_lsu_pc": tonum(trace.get_idu_sym(["x_ct_idu_is_dp", "x_ct_idu_is_dp_inst2", "entry_lsu_pc"], cyc)) << 1,
        "inst3_lsu_pc": tonum(trace.get_idu_sym(["x_ct_idu_is_dp", "x_ct_idu_is_dp_inst3", "entry_lsu_pc"], cyc)) << 1,
        "rob_create0_en": tobool(trace.get_core_sym(["idu_rtu_rob_create0_en"], cyc)),
        "rob_create1_en": tobool(trace.get_core_sym(["idu_rtu_rob_create1_en"], cyc)),
        "rob_create2_en": tobool(trace.get_core_sym(["idu_rtu_rob_create2_en"], cyc)),
        "rob_create3_en": tobool(trace.get_core_sym(["idu_rtu_rob_create3_en"], cyc)),
        "rob_create0_sel": tonum(trace.get_idu_sym(["x_ct_idu_is_ctrl", "is_dis_rob_create0_sel"], cyc)),
        "rob_create1_sel": tonum(trace.get_idu_sym(["x_ct_idu_is_ctrl", "is_dis_rob_create1_sel"], cyc)),
        "rob_create2_sel": tonum(trace.get_idu_sym(["x_ct_idu_is_ctrl", "is_dis_rob_create2_sel"], cyc)),
        "bht_result": tobool(trace.get_ifu_sym(["ipdp_ibdp_bht_result"], cyc)),
        "ipdp_ibdp_branch_result": tonum(trace.get_ifu_sym(["ipdp_ibdp_branch_result"], cyc)) << 1,
        "lbuf_back_br_taken": tobool(trace.get_ifu_sym(["x_ct_ifu_lbuf", "back_br_taken"], cyc)),
        "lbuf_front_br_taken": tobool(trace.get_ifu_sym(["x_ct_ifu_lbuf", "front_br_taken"], cyc)),
        "lbuf_back_br_tarpc": tonum(trace.get_ifu_sym(["x_ct_ifu_lbuf", "back_br_tar_pc"], cyc)) << 1,
        "ind_chgflw_pc": tonum(trace.get_ifu_sym(["x_ct_ifu_ibctrl", "ind_chgflw_pc"], cyc)) << 1,
        "ind_chgflw_vld": tobool(trace.get_ifu_sym(["x_ct_ifu_ibctrl", "ind_chgflw_vld"], cyc)),
    }


def calc_prf(trace, cyc):
    vals, taints = [], []

    # There is no PRF symbol for entry 0. It's hardcoded to 0 as in the ISA to
    # implement architectural register x0
    for reg in range(1, PRF_SIZE):
        vals.append(tonum(trace.get_idu_sym(["x_ct_idu_rf_prf_pregfile", f"x_ct_idu_rf_prf_preg{reg}", "reg_dout"], cyc)))
        taints.append(tonum(trace.get_core_taint(["x_ct_idu_top", "x_ct_idu_rf_prf_pregfile", f"x_ct_idu_rf_prf_preg{reg}", "reg_dout"], cyc)))

    return {"vals": vals, "taints": taints}


def calc_lq(trace, cyc):
    def get_field(i, f):
        return trace.get_lsu_sym(["x_ct_lsu_lq", f"x_ct_lsu_lq_entry_{i}", f], cyc)

    entries = []
    for i in range(LQ_NUM_ENTRIES):
        if not tobool(get_field(i, "lq_entry_vld")):
            continue

        entries.append({
            "i": i,
            "addr0TTo4": tonum(get_field(i, "lq_entry_addr0_tto4")),
            "bytesVld": tonum(get_field(i, "lq_entry_bytes_vld")),
            "secd": tonum(get_field(i, "lq_entry_secd"))
        })

    return entries

def calc_sq(trace, cyc):
    def get_field(i, f):
        return trace.get_lsu_sym(["x_ct_lsu_sq", f"x_ct_lsu_sq_entry_{i}", f], cyc)

    entries = []
    for i in range(SQ_NUM_ENTRIES):
        if not tobool(get_field(i, "sq_entry_vld")):
            continue

        entries.append({
            "i": i,
            "data": tonum(get_field(i, "sq_entry_data")),
            "addr0": tonum(get_field(i, "sq_entry_addr0")),
            "bytesVld": tonum(get_field(i, "sq_entry_bytes_vld")),
        })
    return entries


def calc_lsiq(trace, cyc):
    def get_field(i, f):
        return trace.get_idu_sym(["x_ct_idu_is_lsiq", f"x_ct_idu_is_lsiq_entry{i}"] + f, cyc)

    entries = []
    for i in range(LSIQ_NUM_ENTRIES):
        if not tobool(get_field(i, ["vld"])):
            continue

        entries.append({
            "i": i,
            "pc": tonum(get_field(i, ["pc"])) << 1,
            "dstPreg": tonum(get_field(i, ["dst_preg"])),
            "srcPreg": tonum(get_field(i, ["x_ct_idu_is_lsiq_src0_entry", "preg"])),
        })

    return entries


def calc_retiring(trace, cyc):
    def ret_vld(i):
        return tobool(trace.get_rtu_sym(["x_ct_rtu_rob", "x_ct_rtu_rob_rt", f"retire_inst{i}_vld"], cyc))

    dat = []
    # These are right next to each other in the verilog but the compiler
    # omits part of the symbol name for 1/2 relative to 0
    if ret_vld(0):
        dat.append(tonum(trace.get_rtu_sym(["x_ct_rtu_rob", "x_ct_rtu_rob_rt", f"retire_inst0_cur_pc"], cyc)) << 1)
    if ret_vld(1):
        dat.append(tonum(trace.get_rtu_sym(["rob_retire_inst1_cur_pc"], cyc)) << 1)
    if ret_vld(2):
        dat.append(tonum(trace.get_rtu_sym(["rob_retire_inst2_cur_pc"], cyc)) << 1)

    return dat


def calc_cycle_data(trace, insns):
    '''
    Returns the main chunk of JSON data included in all traces (abbreviated and
    full). Invokes functions that calculate the state of ROB, PRF, SQ, LSIQ, etc.
    for each cycle.
    '''
    return [{
            "rob": calc_rob(trace, insns, cyc),
            "flush": calc_flush(trace, cyc),
            "bufs": calc_bufs(trace, cyc),
            "prf": calc_prf(trace, cyc),
            "lq": calc_lq(trace, cyc),
            "sq": calc_sq(trace, cyc),
            "lsiq": calc_lsiq(trace, cyc),
            "retiring": calc_retiring(trace, cyc),
        } for cyc in range(trace.n_cycles)]


def main(args):
    trace = RawTrace()
    trace.read_from_stdin()
    insns = get_prog_insns(trace.bin_path)
    output = {
        "insns": insns,
        "cycles": calc_cycle_data(trace, insns),
    }

    if args.full:
        output["fullState"] = gen_full_state(trace)

    sys.stdout.write(json.dumps(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--full",
                        help="collect full simulation state (vastly increases trace size)",
                        default=False,
                        action="store_true")
    main(parser.parse_args())
