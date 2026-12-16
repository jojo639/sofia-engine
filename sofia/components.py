"""Component tiers and the Gate 1 set, from Decomposition Protocol v0.6 §3.1 and §3.2."""

# Tier per component number: R required, RU required-or-unknown, C conditional, O optional.
TIERS = {
    1: "R", 2: "R", 3: "R", 4: "RU", 6: "R", 7: "R", 8: "RU", 9: "R", 10: "R",
    11: "R", 12: "RU", 13: "O", 14: "R", 15: "O", 16: "RU",
    17: "RU", 18: "RU", 19: "RU", 20: "RU", 21: "C", 22: "RU", 23: "C",
    24: "RU", 25: "C", 26: "C", 27: "C",
    28: "O", 29: "O", 30: "RU", 31: "O", 32: "C",
}

# §3.2 minimum viable contradiction (Gate 1 set).
GATE1 = {1, 2, 10, 6, 7, 9, 11, 14}


def number(key: str) -> int:
    """'c17_leading_aspect' -> 17."""
    return int(key[1:3])
