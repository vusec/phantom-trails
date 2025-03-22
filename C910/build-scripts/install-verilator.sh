#!/bin/bash

set -e

git clone https://github.com/Teemperor/verilator
cd verilator
# This version is supposed to work.
git checkout v4.216-working

FLAGS="-O3 -march=native"
autoconf
./configure CFLAGS="$FLAGS" CXXFLAGS="$FLAGS" CPPFLAGS="$FLAGS"
make -j `nproc`
sudo make install
