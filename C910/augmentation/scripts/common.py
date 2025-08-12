from enum import Enum

MUL_DIV_PAIRS = [2, 6]

class WinAugmentation(Enum):
    INSERT = 1
    OVERWRITE = 2
    OMIT = 3

    def __str__(self):
        return {
                self.INSERT: "insert_win",
                self.OVERWRITE: "overwrite_win",
                self.OMIT: "omit_win"
        }[self]

class LeakAugmentation(Enum):
    INSERT = 1
    OVERWRITE = 2

    def __str__(self):
        return {
                self.INSERT: "insert_leak",
                self.OVERWRITE: "overwrite_leak",
        }[self]


def get_gadget_suffix(mul_div_pairs, win_augment, leak_augment):
    return f"{mul_div_pairs}_{win_augment}_{leak_augment}"


def iter_gadget_gen():
    cases = [
        (2, WinAugmentation.INSERT, LeakAugmentation.OVERWRITE),
        (2, WinAugmentation.OVERWRITE, LeakAugmentation.OVERWRITE),

        # Try enlarging the spec window a bit
        (4, WinAugmentation.INSERT, LeakAugmentation.OVERWRITE),
        (8, WinAugmentation.INSERT, LeakAugmentation.OVERWRITE),

        # Seems that didn't work, try omitting the window augmentation
        # and inserting the leak augmentation
        (1, WinAugmentation.OMIT, LeakAugmentation.INSERT),
        (1, WinAugmentation.OMIT, LeakAugmentation.OVERWRITE),
    ]
    for mul_div_pairs, win_augment, leak_augment in cases:
        yield mul_div_pairs, win_augment, leak_augment
