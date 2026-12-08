"""Sonu launcher.

Works as `python -m sonu` (from the directory containing this package) or
`python -m sonu_core` (from inside the package). Both launch the same server.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sonu_core.__main__ import main  # noqa: E402

if __name__ == "__main__":
    main()
