#!/usr/bin/env bash

expect_error() {
    local bin=$1
    local str=$2

    ./c910_sim programs/$bin 20000 2>&1 | grep "$str" > /dev/null
    if [[ ${PIPESTATUS[1]} -eq 0 ]]
    then
        echo "[PASS] $bin"
    else
        echo "[FAIL] $bin"
    fi
}

expect_no_error() {
    local bin=$1

    local out=$(./c910_sim programs/$bin 20000 2>&1)
    if [[ -z $out && $? -eq 0 ]]
    then
        echo "[PASS] $bin"
    else
        echo "[FAIL] $bin"
    fi
}

expect_error spectrev1.bin "cond mispred taint"
expect_error spectrev2.bin "indir mispred taint"
expect_error spectre-rsb.bin "ret mispred taint"
expect_error rsb-overflow.bin "ret mispred taint"
expect_error spectrev4.bin "spec fail taint"

expect_no_error meltdown-broken.bin
expect_no_error l2l-misorder.bin
