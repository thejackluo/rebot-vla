#!/usr/bin/env python3
"""Run the Milestone 4 harness test suite.

Only ``04_vla_harness`` is added to ``sys.path``.  Tests never import a sibling
milestone, a model SDK, or robot control.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TESTS = ROOT / "tests"

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

loader = unittest.TestLoader()
suite = loader.discover(str(TESTS), pattern="test_*.py", top_level_dir=str(ROOT))
result = unittest.TextTestRunner(verbosity=2).run(suite)

print()
print(
    "summary: "
    f"run={result.testsRun} "
    f"failures={len(result.failures)} "
    f"errors={len(result.errors)} "
    f"skipped={len(result.skipped)}"
)
sys.exit(0 if result.wasSuccessful() else 1)
