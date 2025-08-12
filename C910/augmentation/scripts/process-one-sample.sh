#!/usr/bin/env bash

main() {
    local sample=$1
    local trace_out=$2
    local asm_out=$3

    local bn=$(basename $sample)

    echo "Running ${bn}"
    ./c910_sim_trace ${sample} 20000 2>/dev/null | ./produce-trace.py > $trace_out

    if [[ ${PIPESTATUS[1]} -ne 0 ]]
    then
        echo "produce-trace.py exited with nonzero status, see logs"
        exit 1
    fi

    local sz=$(ls -lh ${trace_out} | awk '{ print $5 }')
    echo "${bn} produced trace of size ${sz}"

    # Name we use when referring to this case in code
    # Replace the '%' with '_' as it can't be used in a c/asm symbol:
    # e.g, exception_taint%c64dddddaba7f7d3
    local name=$(basename ${sample} | tr '%' '_')
    ./augmentation/scripts/process-trace.py ${name} ${trace_out} ${asm_out}
}

if [[ $# -ne 3 ]]
then
    echo "usage: $0 <sample> <trace_out> <asm_out>"
    exit 1
fi

main $1 $2 $3
