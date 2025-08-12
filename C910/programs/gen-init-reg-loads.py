#!/usr/bin/env python3
import yaml
import sys

def usage(argv):
    print("%s <yaml file>" % argv[0])
    exit(1)

def main():
    if len(sys.argv) != 2:
        usage()

    with open(sys.argv[1], "r") as f:
        reg_vals = yaml.load(f, Loader=yaml.CLoader)
        for r in reg_vals:
            v = reg_vals[r]
            print("li {}, 0x{:x}".format(r, v))

if __name__ == "__main__":
    main()
