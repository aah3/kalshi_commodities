"""python -m perps {download,snapshot,clean,report,selfcheck}"""

from __future__ import annotations

import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="perps", description=__doc__)
    parser.add_argument("command", choices=["download", "snapshot", "clean", "report", "selfcheck"])
    command = parser.parse_args().command
    if command in ("download", "snapshot"):
        from perps.download import run

        run("all" if command == "download" else "snapshot")
    elif command == "clean":
        from perps.clean import run

        run()
    elif command == "selfcheck":
        from perps.selfcheck import main as run

        run()
    else:
        from perps.report import run

        run()


if __name__ == "__main__":
    main()
