"""Entry point for `python -m aynthor`, the console script and the exe.

The order matters. In the exe, nsz's worker processes start this file again, so
`freeze_support()` comes first or each worker opens another window. The `--nsz-cli` check
comes before the Qt import so that process stays a plain command-line tool.
"""

from __future__ import annotations

import multiprocessing
import sys


def main() -> int:
    multiprocessing.freeze_support()

    args = sys.argv[1:]
    if args and args[0] == "--nsz-cli":
        from aynthor.core.nsz_runner import run_nsz_cli

        return run_nsz_cli(args[1:])

    from aynthor.app import run

    return run()


if __name__ == "__main__":
    sys.exit(main())
