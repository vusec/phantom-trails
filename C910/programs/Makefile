BINS= init.bin spectrev1.bin spectrev2.bin spectrev4.bin \
	meltdown-broken.bin spectre-rsb.bin rsb-overflow.bin \
	l2l-misorder.bin

# FIXME: Allow for 2-byte aligned jumps in the simulator
#
# Disable RISCV-C for now. This results in some jump targets not being 4-byte
# aligned. The simulator will complain about this, despite the hardware
# permitting 2-byte aligned jumps.
CFLAGS=-marchrv64imd

all: init-reg-loads.S $(BINS)

init-reg-loads.S: gen-init-reg-loads.py
	./gen-init-reg-loads.py reg-vals.yaml > $@

# init.bin is a bit special as it needs init-reg-loads.S so handle
# it with a custom target
init.bin: init-reg-loads.S init.elf
	riscv64-unknown-elf-objcopy -O binary init.elf init.bin

%.bin: %.elf
	riscv64-unknown-elf-objcopy -O binary $< $@

%.elf: %.o
	riscv64-unknown-elf-ld -T link.ld $< -o $@

%.o: %.S
	riscv64-unknown-elf-gcc -march=rv64imd -c $<

clean:
	rm -f *.bin *.o *.elf init-reg-loads.S
