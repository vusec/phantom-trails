#pragma once
#include <cstdlib>
#include <fcntl.h>
#include <string>
#include <sys/mman.h>
#include <sys/stat.h>

static const char *initCodePath = "/fuzz/programs/init.bin";

static std::string_view readFile(const std::string path) {
    int fd = open(path.c_str(), O_RDONLY);
    if (fd == -1) {
        std::cerr << "Failed to open input file: " << path << "\n";
        std::abort();
    }
    struct stat s;
    const int status = fstat(fd, &s);
    int size = s.st_size;

    char *f = reinterpret_cast<char *>(mmap(0, size, PROT_READ, MAP_PRIVATE, fd, 0));
    return std::string_view(f, size);
}
