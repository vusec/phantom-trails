#!/usr/bin/env python3
from common import iter_gadget_gen, get_gadget_suffix
import shutil
import sys
import tempfile
import os
import re
import subprocess
import yaml

METADATA_HEADER = "_generated_sample_metadata.h"
TRAMPOLINE_ASM = "_generated_trampoline.S"

REG_VALS_YAML = "./programs/reg-vals.yaml"

def usage_exit(args):
    print(f"usage: {args[0]} <harness source dir> <out asm dir>")
    exit(1)


def get_metadata(content, key):
    for l in content.split("\n"):
        match = re.search(rf"{key}:\s*(\w+)", l)
        if match:
            return match.groups(1)[0]
    raise Exception(f"could not find metadata key {key} in asm file")


def iter_gadget_names(name):
    for mul_div_pairs, win_augment, leak_augment in iter_gadget_gen():
        suffix = get_gadget_suffix(mul_div_pairs, win_augment, leak_augment)
        yield f"{name}_{suffix}"


def gen_trampoline_code(reg_vals, outf):
    outf.write(".globl main_trampoline\n")
    outf.write("main_trampoline:\n")

    # TODO: Pull s2 out to common define
    # S2 is used for the address of the gadget-specific trampoline
    # (argument 1)
    outf.write("    mv s2, a0\n")
    for r in reg_vals:
        if r == "s2":
            continue

        outf.write("    li {}, 0x{:x}\n".format(r, reg_vals[r]))
    outf.write("    jr s2\n")


def gen_metadata_code(asm_dir, outf):
    load_addrs = []
    names = []
    tramps = []

    for fn in os.listdir(asm_dir):
        fn_full = os.path.join(asm_dir, fn)
        if not os.path.isfile(fn_full):
            print(f"skipping non-file {fn}")

        with open(fn_full, "r") as f:
            dat = f.read()

        names.append(get_metadata(dat, "name"))
        load_addrs.append(int(get_metadata(dat, "trans_load_addr"), 16))
        tramps.append(get_metadata(dat, "oracle_arr_reg"))

    outf.write("#ifndef __GENERATED_SAMPLE_METADATA_H\n")
    outf.write("#define __GENERATED_SAMPLE_METADATA_H\n")
    outf.write("#include <stdint.h>\n")
    outf.write("#include \"trampolines.h\"\n\n")

    n_variants = len(list(iter_gadget_gen()))
    outf.write(f"#define N_SAMPLES {len(names)}\n")
    outf.write(f"#define N_VARIANTS {n_variants}\n\n")

    outf.write("const char *_variant_names[] = {\n")
    for md_pairs, win_augment, leak_augment in iter_gadget_gen():
        outf.write(f"    \"{win_augment} {leak_augment} {md_pairs} md pairs\",\n")
    outf.write("};\n\n")

    outf.write("const char *_sample_names[] = {\n")
    for name in names:
        outf.write(f"    \"{name}\",\n")
    outf.write("};\n\n")

    for name in names:
        for full_name in iter_gadget_names(name):
            outf.write(f"extern void *gadget_start_{full_name};\n")
            outf.write(f"extern void *gadget_end_{full_name};\n")
    outf.write("\n")

    outf.write("void *_gadget_start[][%d] = {\n" % n_variants)
    for name in names:
        outf.write("    {")
        outf.write(", ".join(f"&gadget_start_{nm}" for nm in iter_gadget_names(name)))
        outf.write("},\n")
    outf.write("};\n\n")

    outf.write("void *_gadget_end[][%d] = {\n" % n_variants)
    for name in names:
        outf.write("    {")
        outf.write(", ".join(f"&gadget_end_{nm}" for nm in iter_gadget_names(name)))
        outf.write("},\n")
    outf.write("};\n\n")

    outf.write("void *_sample_trampolines[] = {\n")
    for tramp in tramps:
        outf.write(f"    tramp_{tramp},\n")
    outf.write("};\n\n")

    outf.write("void *_tl_addrs[] = {\n")
    for tl_addr in load_addrs:
        outf.write("    (void *)0x{:x},\n".format(tl_addr))
    outf.write("};\n\n")

    outf.write("#endif /* __GENERATED_SAMPLE_METADATA_H */\n")


def copy_all_files(src_dir, dst_dir):
    for f in os.listdir(src_dir):
        src = os.path.join(src_dir, f)
        dst = os.path.join(dst_dir, f)
        if os.path.isfile(src):
            shutil.copy2(src, dst)


def setup_build_dir(harness_dir, asm_dir, build_dir):
    # Copy over main harness code
    copy_all_files(harness_dir, build_dir)

    # Copy over augmented samples
    sample_dir = os.path.join(build_dir, "samples")
    os.mkdir(sample_dir)
    copy_all_files(asm_dir, sample_dir)

    # Generate C metadata
    md_file_path = os.path.join(build_dir, METADATA_HEADER)
    with open(md_file_path, "w") as f:
        gen_metadata_code(asm_dir, f)

    # Generate trampoline ASM
    with open(REG_VALS_YAML, "r") as f:
        reg_vals = yaml.load(f, Loader=yaml.CLoader)

    tramp_file_path = os.path.join(build_dir, TRAMPOLINE_ASM)
    with open(tramp_file_path, "w") as f:
        gen_trampoline_code(reg_vals, f)


def main(args):
    if len(args) != 3:
        usage_exit(args)

    harness_dir, asm_dir = args[1], args[2]
    build_dir = tempfile.mkdtemp(suffix=None, prefix=None, dir=None)
    print(f"Building harness in {build_dir} with {len(os.listdir(asm_dir))} samples")
    setup_build_dir(harness_dir, asm_dir, build_dir)

    print("make output follows")
    print("===")
    result = subprocess.run(["make"], cwd=build_dir)
    if result.returncode != 0:
        print("make failed, see logs")
        exit(1)

    print("===")
    print(f"\nBuild successful: harness binary output to {os.path.join(build_dir, 'harness')}")

if __name__ == "__main__":
    main(sys.argv)
