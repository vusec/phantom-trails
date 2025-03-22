BINS=init.bin spectrev1.bin spectrev2.bin spectrev4.bin meltdown-broken.S

# FIXME: Allow for 2-byte aligned jumps in the simulator
#
# Disable RISCV-C for now. This results in some jump targets not being 4-byte
# aligned. The simulator will complain about this, despite the hardware
# permitting 2-byte aligned jumps.
CFLAGS=-marchrv64imd

all: $(BINS)

%.bin: %.elf
	riscv64-unknown-elf-objcopy -O binary $< $@

%.elf: %.o
	riscv64-unknown-elf-ld -T link.ld $< -o $@

%.o: %.S
	riscv64-unknown-elf-gcc -march=rv64imd -c $<

clean:
	rm -f *.bin *.o *.elf
