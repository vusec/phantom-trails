#!/usr/bin/env bash
set -e
PHASES="base llvm sim fuzzer"

main() {
    for phase in ${PHASES}
    do
        docker build \
            --network=host .. -t phantom-trails.c910.${phase} -f docker/Dockerfile.${phase}
    done
}

main
