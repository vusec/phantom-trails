#!/usr/bin/env bash

main() {
    local sample_dir=$1
    local out_dir=$2

    mkdir -p $out_dir/traces
    mkdir -p $out_dir/logs/
    mkdir -p $out_dir/asm

    ls $sample_dir/* |
        parallel \
            --bar --joblog joblog.txt \
            "./augmentation/scripts/process-one-sample.sh {} ${out_dir}/traces/{/}.json ${out_dir}/asm/{/}.S > ${out_dir}/logs/{/}.log 2>&1"
}

if [[ $# -ne 2 ]]
then
    echo "usage: $0 <sample_dir> <out_dir>"
    exit 1
fi

# Silence nag
echo 'will cite' | parallel --citation 1>/dev/null 2>&1

main $1 $2
