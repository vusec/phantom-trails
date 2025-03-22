#!/bin/bash
set -e

COMMON_INCLUDES="-I. -I/driver/ArchSim/spike/build -I/driver/ArchSim/wrapper/src -I/driver/ArchSim/spike -I/usr/local/share/verilator/include -I/usr/local/share/verilator/include/vltstd -I cpu/smart_run/work/obj_dir/ -I/driver/Fuzzer/"
COMMON_DEFINES="-O3 -g -DVM_COVERAGE=0 -DVM_SC=0 -DVM_TRACE=0 -DVM_TRACE_FST=0 -faligned-new -fcf-protection=none"
COMMON_SOURCES="/driver/main.cpp /driver/simwrapper.cpp"

cd /fuzz
/build-scripts/gen-dump-code.py > /driver/dump.cpp

g++  $COMMON_INCLUDES  $COMMON_DEFINES  /driver/ArchSim/wrapper/SpikeWrapper.so \
    objs/*.a verilator/include/verilated.cpp $COMMON_SOURCES -o c910_sim

g++  $COMMON_INCLUDES  $COMMON_DEFINES  /driver/ArchSim/wrapper/SpikeWrapper.so \
    objs/*.a verilator/include/verilated.cpp $COMMON_SOURCES /driver/dump.cpp -DPRODUCE_TRACE -o c910_sim_trace

g++  $COMMON_INCLUDES  $COMMON_DEFINES  /driver/ArchSim/wrapper/SpikeWrapper.so \
    objs/*.a verilator/include/verilated.cpp /driver/arch-sim.cpp -o c910_arch_sim
