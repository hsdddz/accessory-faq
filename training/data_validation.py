"""Split integrity checks shared by training and tests."""

import re

EXCLUDED_PAIRS = [{"shipping_004", "shipping_010"}]


def normalized(text):
    return re.sub(r"[\W_]", "", text)


def check_disjoint(train, held_out):
    for field, transform in [
        ("text", normalized),
        ("source_group", str),
        ("query_id", str),
    ]:
        left = {transform(r[field]) for r in train}
        right = {transform(r[field]) for r in held_out}
        if left & right:
            raise ValueError(
                f"Training/validation overlap in {field}: {sorted(left & right)}"
            )
