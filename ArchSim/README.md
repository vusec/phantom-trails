# Spike Architectural Simulator and Wrapper

This directory contains the code used for the architectural simulation
component of Phantom Trails. The code is structured as follows:

```
.
├── README.md
├── spike                   # Spike architectural simulator
│   ├── build-spike.sh
│   ├── patches             # Patches applied to Spike by build script
│   └── riscv-isa-sim       # Upstream Spike (submodule)
└── wrapper                 # Our wrapper around the patched Spike
    ├── build-wrapper.sh
    ├── iface               # Interface (users should only need to include this)
    └── impl                # PIMPL-separated wrapper implementation
```

The build of the upstream Spike architectural simulator (in `spike/`) and our
wrapper (in `wrapper/`) is separated such that changes to the wrapper do not
necessitate a rebuild of the entire Spike library (which is very slow).

## Spike Patch

We patch spike for two main reasons:
1. Record every byte that is fetched or loaded architecturally
2. Discard programs that are not interesting, or would cause problems during
    cycle-accurate simulation

### Hooks and Discarding

There are a few cases where we can already decide to discard a program based on
the architectural simulation alone. In particular, we add a few flags to
`processor_t` and install hooks that can set these flags if the corresponding
condition is verified (e.g., storing to a code region raises the
`self_modifying` flag).

> Note that hooks are initially disabled, and are enabled only when the first
> fuzzer-generated instruction is executed (i.e., after initialization).

- a **jump hook** that checks if a program:

    1. <details><summary>Jumps outside of the code region</summary>
        <i>Rationale</i>: we want to make sure that only instructions produced by
        the fuzzer are executed - JITting is not allowed. Moreover, since
        all DRAM locations are initially 0, there's no interesting place to
        jump to outside of the fuzzer-generated program.

        </details>
    2. <details><summary>Branches to the next instruction</summary>
        <i>Rationale</i>: if both sides of a branch are identical, we cannot
        easily understand whether the branch was trained or not
        </details>

    3. <details><summary>Jumps in the middle of an instruction</summary>
        <i>Rationale</i>: programs are generated one instruction at a time, the
        presence of "shadow" program interleaved with the original one would
        hinder classification
        </details>
- a **store hook** that checks if a program:
    1. <details><summary>Stores to a code region</summary>
        <i>Rationale</i>: We want to avoid self-modifying code - see the paper for further explanation on why.
        </details>
    1. <details><summary>Stores to a forbidden region</summary>
        <i>Rationale</i>: For MDS detection, we added the possibility of
        defining regions that should be accessed _only_ during initialization, i.e., they should never be accessed architecturally by the program.
        </details>

- a **load hook** that checks if a program:
    1. <details><summary>Loads from a forbidden region</summary>
        <i>Rationale</i>: For MDS detection, we added the possibility of
        defining regions that should be accessed _only_ during initialization, i.e., they should never be accessed architecturally by the program.
        </details>

### Usage

When using our modified spike, consumers need to define the following:
- **Code Regions**: Range(s) that contain fuzzer-generated code
    - Jumping outside of these regions is prohibited
    - Storing to these regions is prohibited
    - The first time an instruction is executed from this region indicates that the initialization has ended
- (optional) **Forbidden Region**: Range(s) that should not be accessed architecturally (MDS only)
    - Any actions to this regions is prohibited

