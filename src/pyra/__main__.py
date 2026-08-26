"""Allow ``python -m pyra`` to drive the toolchain."""

import sys

from .cli import main

if __name__ == "__main__":
    sys.exit(main())
