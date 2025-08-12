.global child_signal_handler
child_signal_handler:
    # exit(0)
    li a7, 93 # syscall no for exit
    li a0, 0 # arg 0
    ecall
