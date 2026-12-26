"""Export KnoxMap's authoritative category -> enum mapping as JSON for blood/validate_tbx."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools import validate_tbx as vt


def main(argv: list[str]) -> int:
    data = {k: sorted(v) for k, v in sorted(vt.CATEGORY_ENUMS.items())}
    text = json.dumps(data, indent=2) + "\n"
    if len(argv) >= 2:
        with open(argv[1], "w", encoding="utf-8") as fh:
            fh.write(text)
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
