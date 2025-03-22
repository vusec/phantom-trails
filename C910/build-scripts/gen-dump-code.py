#!/usr/bin/env python3
'''
This script generates C++ code that is compiled into the final driver binary
with dumping functionality. The C++ object containing all the state in the C910
simulation is ~32 MB, with ~31.8MB being RAM. While we could dump the entire 32
MB of state on each cycle, this quickly gets out of hand and the scripts
involved become prohibitively slow for all but the most trivial simulations.

Instead, we "slice and dice" the C++ object with all the simulation state. This
script generates C++ code that outputs (to stdout) ranges of the object that
contain only u-arch buffers that 1) are not ram, and 2) are < 1024 bytes. This
reduces the state to a few hundred KB--much more manageable.

The generated code also outputs a line of JSON indicating which ranges will be
output. This line can be read by processing scripts to determine what parts of
the simulation are output, and reconstruct the state as needed.
'''

import re
from subprocess import Popen, PIPE
from sys import stdout

includes = '''#include <stdio.h>
#include <unistd.h>
#include "simwrapper.h"
#include </clang/llvm/compiler-rt/include/tainting.h>

'''

output_funcs = '''
void outputDumpInfo(std::string binPath) {
  std::cout << "{";
  std::cout << "\\"binPath\\":" << '"' << binPath << '"' << ",";
  std::cout << "\\"ranges\\":";
  std::cout << "[";
  for (size_t i = 0; i < nranges; i++) {
    std::cout << '[' << starts[i] << ',' << sizes[i] << ']';
    if (i != nranges - 1)
      std::cout << ',';
  }
  std::cout << "]";
  std::cout << "}" << std::endl;
}

void dumpSim(SimWrapper *sim) {
  for (size_t i = 0; i < nranges; i++) {
    if (fwrite((const char *)sim->top->rootp + starts[i], sizes[i], 1, stdout) != 1) {
        perror("fwrite");
        exit(1);
    }
  }
}

void dumpTaint(SimWrapper *sim) {
  for (size_t i = 0; i < nranges; i++) {
    Tainting::checkRange((void *)((const char *)sim->top->rootp + starts[i]), taintCopyBuf, sizes[i]);
    if (fwrite(taintCopyBuf, sizes[i], 1, stdout) != 1) {
        perror("fwrite");
        exit(1);
    }
  }
}
'''

pahole_regex = re.compile(r"([^ \}]+)\;\s*\/\*\s*(\d+)\s+(\d+)\s*\*\/")
common_pref = "top__DOT__x_soc__"
def gen_ranges():
    # -M is important to avoid spurrious data (only print stuff that takes up space)
    proc = Popen(["pahole", "-M", "-C", "Vtop___024root", "cpu/smart_run/work/obj_dir/Vtop__ALL.a"], stdout=PIPE, stderr=PIPE)
    stdout, _ = proc.communicate()

    # Parse pahole output
    dat = []
    for l in stdout.decode("ascii").split("\n"):
        res = pahole_regex.search(l)
        if res is None or len(res.groups()) != 3:  # Not a symbol
            continue

        sym, off, size = res.groups()
        dat.append((sym, int(off), int(size)))

    # Generate dumpable ranges

    # list of [start, end], each range is given by the closed interval [start, end]
    ranges = []
    start = None
    nsyms = 0
    for sym, off, size in dat:
        # Omit RAM and any buffers > 1024 bytes (99% of the state)
        if "spsram" in sym or size > 1024:
            start = None  # Break current range
            continue
        else:
            # Include this symbol in the ranges
            nsyms += 1
            if start is not None:
                # Currently outputting a range, just add to it
                ranges[-1][1] = off + size
            else:
                # New Range
                start = off
                ranges.append([start, start + size])

    # Convert the list of [start, end] to a list of [start, size] where the
    # range is defined by the half-open interval [start, start + size) We work
    # in terms of [start, end] above then convert to [start, start + size) as
    # it makes it much easier to deal with holes in the struct in the code
    # above
    ranges = [(a, b - a) for a, b in ranges]
    return ranges, nsyms


def write_range_array(ranges, nsyms):
    range_sizes = [b for _, b in ranges]
    len_bytes = sum(range_sizes)
    largest_range = max(range_sizes)

    stdout.write(f"// {len(ranges)} ranges totaling {len_bytes} bytes\n")
    stdout.write(f"// Ranges cover {nsyms} unique symbols\n")
    stdout.write(f"size_t taintCopyBuf[{largest_range}];\n")
    stdout.write(f"size_t nranges = {len(ranges)};\n")
    stdout.write("size_t starts[] = {\n")
    for start, end in ranges:
        stdout.write(f"  {start}, // end index {start + end}\n")
    stdout.write("};\n\n")

    stdout.write("size_t sizes[] = {\n")
    for _, size in ranges:
        stdout.write(f"  {size},\n")
    stdout.write("};\n")


def main():
    stdout.write(includes)
    ranges, nsyms = gen_ranges()
    write_range_array(ranges, nsyms)
    stdout.write(output_funcs)

if __name__ == "__main__":
    main()
