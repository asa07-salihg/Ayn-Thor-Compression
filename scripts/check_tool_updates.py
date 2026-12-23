"""List the converter tools that have a newer version.

    python scripts/check_tool_updates.py

Exits with 1 if there are any. It changes nothing, because a new version has to be tried and
its checksum added to `core/tools/manifest.py` by hand.
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from aynthor.core.tools.manifest import TOOL_SPECS
from aynthor.core.tools.versions import Status, VersionReport, check_all

_MARK = {
    Status.CURRENT: "current ",
    Status.BEHIND: "BEHIND  ",
    Status.MANUAL: "MANUAL  ",
    Status.UNKNOWN: "ERROR   ",
    Status.PIP: "skip    ",
}


def main() -> int:
    reports: list[VersionReport] = []

    def show(report: VersionReport) -> None:
        line = f"  {_MARK[report.status]} {report.spec.label}: {report.spec.version}"
        if report.detail:
            line += f"  ({report.detail})"
        print(line, flush=True)
        reports.append(report)

    check_all(TOOL_SPECS, on_report=show)

    behind = [r for r in reports if r.status is Status.BEHIND]
    unchecked = [r for r in reports if r.status in (Status.MANUAL, Status.UNKNOWN)]

    print()
    if behind:
        print(f"{len(behind)} behind: {', '.join(r.label for r in behind)}")
        print("Try the new version, then change its link and checksum in manifest.py.")
    if unchecked:
        print(f"{len(unchecked)} not checked: {', '.join(r.label for r in unchecked)}")
    if not behind and not unchecked:
        print("Everything is up to date.")
    return 1 if behind else 0


if __name__ == "__main__":
    raise SystemExit(main())
