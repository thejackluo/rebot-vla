"""Validation helpers for rebot recording bundles.

The public entry point is :func:`data_checker.validation.validate_episode`.
The legacy LeRobot checker in ``check_episodes.py`` bridges through
:mod:`data_checker.legacy_bridge` and keeps its CSV/Markdown convenience
outputs.
"""

from .validation import REPORT_SCHEMA_VERSION, validate_episode

__all__ = ["REPORT_SCHEMA_VERSION", "validate_episode"]
