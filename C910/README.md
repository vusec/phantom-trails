# Phantom Trails C910 Setup

This directory contains the Phantom Trails setup for fuzzing the
[openC910](https://github.com/XUANTIE-RV/openc910) RISC-V CPU from T-Head
semiconductor.

## Usage

All C910 fuzzing takes place inside a custom Docker container which can be
built by invoking `./build.sh`; This will take a while. When finished, you can
use `./shell.sh` to get a shell inside the container. From there, run
`./fuzz.sh` to start fuzzing, or directly invoke the `c910_sim*` binaries to
run Phantom Trails on specific programs.

The Docker build is split up into four separate images, each of which is based
on the previous:

1) `docker/Dockerfile.base`: contains core dependencies (RISC-V toolchain, disassembler, verilator, etc.)
2) `docker/Dockerfile.llvm`: contains our customcLLVM with taint tracking
3) `docker/Dockerfile.sim`: contains the verilated C++ and compiled simulation object files 
4) `docker/Dockerfile.fuzzer`: contains the top-level driver binaries and fuzz script

## Directory layout

```
.
|-- build-scripts     # Scripts invoked during docker build
|-- build.sh          # Top-level build script
|-- c910-upstream     # Upstream c910 RTL (submodule)
|-- docker            # Dockerfiles
|-- instrumentation   # Wrapper scripts to invoke afl-cc when building
|-- programs          # Vulnerability reproductions and bootstrapping code
|-- README.md
|-- shell.sh          # Run to get a shell in the contianer
|-- sim-driver        # Driver binary code
`-- utils             # User-runnable utility scripts
```
