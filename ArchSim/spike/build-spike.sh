set -e

# Apply our custom Spike patches
pushd riscv-isa-sim
for p in ../patches/*
do
    patch -p1 < $p
done
popd

# Build spike with patches applied
FLAGS="-O3 -static-libstdc++ -static-libgcc -fPIC"
mkdir -p build
pushd build
../riscv-isa-sim/configure CFLAGS="$CFLAGS $FLAGS" CXXFLAGS="$CXXFLAGS $FLAGS" CPPFLAGS="$CXXFLAGS $FLAGS"
HWFUZZ_NO_DFSAN=1 AFL_PASSTHROUGH=1 make -j`nproc`
popd
