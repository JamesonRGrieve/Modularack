# SPDX-License-Identifier: AGPL-3.0-or-later
"""The modularack.dev site's pages, written from the code so they can't drift from it.

`uv run python -m modularack.docs DIR` writes `index.md` (the README), `designs.md` (every reference design)
and `failed-experiments.md` into DIR, for MkDocs (`mkdocs.yml`). Nothing is built or solved: the pages
list names and reasons only.
"""

from __future__ import annotations

import sys
from pathlib import Path

from .reference import FAILED_EXPERIMENTS, reference_builders

GROUPS = (
    ("chassis_", "Chassis"),
    ("rack_", "Printed racks"),
    ("rails_", "Server rails"),
    ("shelf_", "Shelves"),
    ("coupons", "Test coupons"),
)


def designs_page() -> str:
    names = list(reference_builders())
    lines = [
        "# Reference designs",
        "",
        f"{len(names)} reference designs. Each one builds, fits the print bed, prints without supports and",
        "assembles without interference (the test suite checks every one). Build one with",
        "`uv run modularack-build build NAME`.",
        "",
    ]
    for prefix, title in GROUPS:
        group = [n for n in names if n.startswith(prefix)]
        if group:
            lines += [f"## {title}", "", *(f"- `{n}`" for n in group), ""]
    rest = [n for n in names if not any(n.startswith(p) for p, _ in GROUPS)]
    if rest:
        lines += ["## Other", "", *(f"- `{n}`" for n in rest), ""]
    return "\n".join(lines)


def failed_page() -> str:
    lines = [
        "# Failed experiments",
        "",
        "Designs that were built and tested and don't reach the safety factor of 2. They're kept so the result",
        "can be reproduced (`uv run modularack-build build NAME`, `uv run modularack-fea NAME`), but they aren't",
        "reference designs.",
        "",
        "All four are square-hole ears with nothing propping them, hung in a two-post rack. They pass in a",
        "four-post rack (the rear supports take the overturning moment), or in a two-post rack with a knee",
        "brace or web clamp: see the reference designs `chassis_19in_1U_snap_braced`,",
        "`chassis_19in_1U_snap_rear` and `chassis_19in_1U_hook_web`.",
        "",
        "| Design | Why it fails |",
        "|---|---|",
        *(f"| `{name}` | {reason} |" for name, reason in FAILED_EXPERIMENTS.items()),
        "",
        "The analysis is in the [strength section](index.md#strength).",
        "",
    ]
    return "\n".join(lines)


def write(output: Path, readme: Path = Path("README.md")) -> None:
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.md").write_text(readme.read_text())
    (output / "designs.md").write_text(designs_page())
    (output / "failed-experiments.md").write_text(failed_page())
    (output / "CNAME").write_text("modularack.dev\n")


def main() -> None:
    write(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("build/docs"))


if __name__ == "__main__":
    main()
