#!/usr/bin/env python3
"""
This script calculates the minimum number of required successes we need for
each allowable set size to declare a sample successfully reproduced.

https://math.stackexchange.com/a/684905
"""

import math

# Number of trials we run for each sample
N = 32

def odds(x, sz_a):
    acc = 0
    p = 1 / sz_a
    for k in range(x, N + 1):
        acc += math.comb(N, k) * (p**k) * ((1-p)**(N-k))
    return acc

def graph():
    print(f"For N = {N} trials")
    print(f"allowable_set_sz, required_successes")
    last = 9999
    for i in range(256, 0, -1):
        for j in range(1, 33):
            if odds(j, i) < 0.01:
                if j != last:
                    last = j
                    print(f"{j},{i}")
                break

graph()
