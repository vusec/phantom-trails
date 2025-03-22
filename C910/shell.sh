#!/usr/bin/env bash
set -e

main() {
    local output_dir=$(date +"%Y.%m.%d-%H:%M:%S")
    mkdir -p output/${output_dir}

    # Add CAP_PERFMON to allow the use of perf for performance debugging
    docker run \
        --rm -it \
        --cap-add PERFMON \
        --mount type=bind,source=$(pwd)/..,target=/shared \
        --mount type=bind,source=$(pwd)/output/${output_dir},target=/fuzz/out \
        phantom-trails.c910.fuzzer /bin/bash
}

main
