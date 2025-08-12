.PHONY: all clean

HARNESS_SRCS=harness.c signal.S _generated_trampoline.S _generated_sample_metadata.h trampolines.S
INPUT_JSON=spectrev1.json
SAMPLES=$(wildcard samples/*)

all: harness

harness: $(HARNESS_SRCS) $(SAMPLES)
	 riscv64-unknown-linux-gnu-gcc -O2 -g -static $(HARNESS_SRCS) $(SAMPLES) -lm -o $@

clean:
	rm -f harness
