#!/bin/bash

mkdir -p in

# addi x1, x0, 123
echo -n -e '\x93\x00\xb0\x07' > in/single_cycle
for i in $(seq 1 1); do

  # addi x1, x1, 3
  echo -n -e '\x93\x80\x30\x00' >> in/single_cycle

  # addi x1, x0, 123
  #echo -n -e '\x07\xf0\x00\x93' >> in/single_cycle
  # addi x3, x0, 1
  echo -n -e '\x93\x01\x10\x00' >> in/single_cycle

  # lui e9fb00b7  rd=1  imm20=e9fb0
  #echo -n -e '\xe9\xfb\x00\xb7' >> in/single_cycle
done
