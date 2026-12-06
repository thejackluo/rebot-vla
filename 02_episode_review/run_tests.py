"""Independent test runner for the episode review component.

Adds only this numbered root to ``sys.path`` and discovers unittest modules
under ``tests/``.  Sibling components are never imported here.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main() -> int:
    root_text = str(ROOT)
    if root_text not in sys.path:
        sys.path.insert(0, root_text)

    loader = unittest.TestLoader()
    suite = loader.discover(
        start_dir=str(ROOT / "tests"),
        pattern="test_*.py",
        top_level_dir=root_text,
    )
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    print()
    print(
        "Ran {ran} tests: {failures} failures, {errors} errors, {skipped} skipped".format(
            ran=result.testsRun,
            failures=len(result.failures),
            errors=len(result.errors),
            skipped=len(result.skipped),
        )
    )
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
