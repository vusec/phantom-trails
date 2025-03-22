#!/bin/bash

echo 'asdf' > expected
export FUZZING_EXPECTED_LIST=expected

mkdir -p in_sim
echo "abcd" > in_sim/empty
mkdir -p out

sim-fuzzer -s -i in_sim -o out/ "$@" ./c910_sim @@ 20000
date
