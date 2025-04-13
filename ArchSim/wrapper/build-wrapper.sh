set -e
LIBS=$(find ../spike/build/ -name "*.a")
FLAGS="-O3 -static-libstdc++ -static-libgcc -fPIC ${LIBS} -fuse-ld=lld"
SOURCES=$(find src/ -name "*.cpp")

g++ -std=c++17 -g $SOURCES $FLAGS -o SpikeWrapper.so -shared \
             -I../spike -I../spike/build/ -L../spike/build/
