from __future__ import annotations

import sys

from examsaver.__main__ import main

if __name__ == "__main__":
    # A packaged app is usually opened from a desktop shortcut. Use the
    # small control window by default, while keeping CLI flags available.
    if len(sys.argv) == 1:
        sys.argv.append("--desktop")
    main()
