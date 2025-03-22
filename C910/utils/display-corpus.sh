#!/bin/bash
echo "Corpus:"
cd /fuzz/out
find . -type f -name "size:*" -printf "%T@ %p\n" | sort -rn | grep -v metadata | cut -d ' ' -f 2 | xargs inst-disassembler
