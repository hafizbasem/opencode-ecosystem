# -*- coding: utf-8 -*-
import sys


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass
    from .cli import main as cli_main

    cli_main(sys.argv[1:])


if __name__ == "__main__":
    main()
