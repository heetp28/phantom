"""CLI helper invoked by the Windows File Explorer 'Add to Phantom' context menu."""

import sys
from pathlib import Path

from phantom.core.database import initialize_database
from phantom.modules.launcher.manager import add_launcher_bookmark


def main() -> int:
    if len(sys.argv) < 2:
        return 1

    target = Path(sys.argv[1]).expanduser().resolve()
    if not target.exists():
        return 1

    initialize_database()
    name = target.name or str(target)
    ok, _ = add_launcher_bookmark("Files", name, str(target))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
