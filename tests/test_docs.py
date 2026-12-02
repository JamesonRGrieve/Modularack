# SPDX-License-Identifier: AGPL-3.0-or-later
"""The modularack.dev pages list every reference design and every failed experiment."""

from pathlib import Path

from modularack.docs import write
from modularack.reference import FAILED_EXPERIMENTS, reference_builders


def test_site_pages_list_the_designs(tmp_path: Path) -> None:
    write(tmp_path, Path(__file__).parent.parent / "README.md")
    designs = (tmp_path / "designs.md").read_text()
    failed = (tmp_path / "failed-experiments.md").read_text()
    for name in reference_builders():
        assert f"`{name}`" in designs
    for name, reason in FAILED_EXPERIMENTS.items():
        assert f"| `{name}` | {reason} |" in failed
        assert f"`{name}`" not in designs
    assert (tmp_path / "CNAME").read_text() == "modularack.dev\n"
    assert (tmp_path / "index.md").read_text().startswith("#")
