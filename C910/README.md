# Phantom Trails C910 Setup

This directory contains the Phantom Trails setup for fuzzing the Alibaba T-Head
[openC910](https://github.com/XUANTIE-RV/openc910) RISC-V CPU and
augmenting/reproducing produced samples on real hardware such as the
[BeagleV-Ahead](https://www.beagleboard.org/boards/beaglev-ahead).

## Directory layout

```
.
|-- augmentation      # Scripts for augmenting samples for testing on real hardware
|-- beaglev-ahead     # Patches for reproducing samples on the BeagleV-Ahead
|-- build-scripts     # Scripts invoked during docker build
|-- build.sh          # Top-level build script
|-- c910-upstream     # Upstream c910 RTL (submodule)
|-- docker            # Dockerfiles
|-- instrumentation   # Wrapper scripts to invoke afl-cc when building
|-- programs          # Vulnerability reproductions and bootstrapping code
|-- README.md
|-- shell.sh          # Run to get a shell in the contianer
|-- sim-driver        # Driver binary code
|-- utils             # User-runnable utility scripts
`-- viz               # Web-based trace visualizer 
```

## Building

All C910 fuzzing and augmentation takes place inside a custom Docker container
which can be built by invoking `./build.sh`; This will take a while; a RISC-V
GNU toolchain and a custom LLVM need to be built. When finished, you can use
`./shell.sh` to get a shell inside the container.

Once you have a shell, run `./test.sh` as a quick correctness check. It will
run all prewritten samples under `./programs` (e.g., Spectre v1, v2, etc.) and
ensure they are flagged as required.

From the shell, run `./fuzz.sh` from the initial working directory to start
fuzzing, or directly invoke the `c910_sim*` binaries (see below) to run Phantom
Trails on specific programs.

The Docker build is split up into four separate images, each of which is based
on the previous:

1) `docker/Dockerfile.base`: contains core dependencies (RISC-V toolchain, disassembler, verilator, etc.)
2) `docker/Dockerfile.llvm`: contains our customcLLVM with taint tracking
3) `docker/Dockerfile.sim`: contains the verilated C++ and compiled simulation object files
4) `docker/Dockerfile.fuzzer`: contains the top-level driver binaries and fuzz script

## C910 Simulation Binaries

The build process produces 3 C910 simulation binaries. They are:

- `c910_sim`: Cycle-accurate simulation binary used for fuzzing
- `c910_sim_trace`: Cycle-accurate simulation binary that produces a "trace" that can be turned into JSON (see below)
- `c910_arch_sim`: Architectural simulation binary

Each binary takes an input program and number of cycles to run the simulation
for.

## Producing Traces

The `c910_sim_trace` binary produces a "trace", a nearly complete binary dump
of the microarchitectural state of the C910 on each cycle. This is meant to be
piped into the script at `utils/produce-trace.py` to convert this data into
easy-to-parse JSON. For example:

```
./c910_sim_trace <binary> <number of cycles> | ./utils/produce-trace.py > trace.json
```

By default, `produce-trace.py` will produce a trace that only contains a small
subset of the microarchitectural state. If desired, the `--full` argument can
be passed to `produce-trace.py` to produce a "full" trace, in which the entire
microarchitectural state is included. These traces are intended to be loaded
into analysis tools for reverse-engineering purposes. Note that full traces are
much larger than their "shallow" counterparts. A full trace spanning a few
thousands of cycles can easily be in the tens to hundreds of megabytes.

## Augmentation

Once the fuzzer has found vulnerabilities, the corresponding code can be
"augmented" for testing on real hardware. Scripts to do this can be found under
`./augmentation`. This process consists of three steps:

1) Re-run each vulnerability sample to produce a JSON trace, as described in the previous section
2) Use the information in the traces to produce "augmented" assembly
3) Build the augmented assembly into a harness binary that can be invoked on real hardware

Steps 1 and 2 are performed by the script at
`augmentation/scripts/process-samples.sh`. It can be invoked as follows:

```
 ./augmentation/scripts/process-samples.sh <samples> <output_dir>
```

`<samples>` should be a directory containing binary samples produced during
fuzzing; `./fuzz.sh` outputs these under `out/causes` in the initial working
directory of the container. `<output_dir>` specifies a directory name to output
the augmented assembly and traces.

When `process-samples.sh` finishes, the `<output_dir>` directory will contain
three subdirectories:

- `asm`: Augmented assembly
- `logs`: Logs produced during augmentation of each sample
- `traces`: JSON execution traces for each sample (useful for debugging/reversing purposes)

Once `process-samples.sh` is done, step 3 can be performed with the script at
`./augmentation/scripts/build.py`. It takes the path to the harness binary
source (`augmentation/harness`) and a directory containing augmented assembly
(the `asm` subdirectory in the output directory of `./process-samples.sh`):

```
./augmentation/scripts/build.py ./augmentation/harness <asm path>
```

`build.py` will print the location of the produced harness binary, which can
then be copied to the real-world device containing an OpenC910, and run.

## Notes on the BeagleV-Ahead

Note that as of 2025-07-10, the BeagleV-Ahead images published on the
[Beagleboard website](https://www.beagleboard.org/distros) are unstable. Kernel
panics and lockups frequently occur when running the harness binary. This is
likely a result of them using a older, more immature RISC-V Linux kernel.

An much more stable image using a newer kernel can be built from the [official
sources](https://github.com/beagleboard/xuantie-ubuntu). We have successfully
tested the harness binary with minimal issues using the _Debian_ image built
from  commit `ae84abe` in that repository.

Note also that, as of 2025-07-10, images built from that repository disable
_indirect_ branch prediction via a write to the `mhcr` register early in boot.
This will make Spectre v2 and Spectre RSB samples impossible to reproduce. This
can be fixed by applying the patch at
`./beaglev-ahead/beagleboard-u-boot.patch` to the `u-boot` submodule in the
above-cited repository.
