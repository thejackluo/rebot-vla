"""Source adapter registry."""

from __future__ import annotations

from ..records import domain_error

_ADAPTERS = {}


def _load():
    global _ADAPTERS
    if _ADAPTERS:
        return
    from .collector_csv import CollectorCsvAdapter
    from .fixture import FixtureAdapter
    from .lerobot_v3 import LeRobotV3Adapter
    from .simulation_export import SimulationExportAdapter
    from .video_only import VideoOnlyAdapter

    _ADAPTERS = {
        "lerobot": LeRobotV3Adapter,
        "collector_csv": CollectorCsvAdapter,
        "simulation_export": SimulationExportAdapter,
        "video_only": VideoOnlyAdapter,
        "fixture": FixtureAdapter,
    }


def build_adapter(registration):
    _load()
    kind = registration.get("kind") if isinstance(registration, dict) else None
    adapter_class = _ADAPTERS.get(kind)
    if adapter_class is None:
        domain_error(
            "invalid_record",
            "unsupported source kind",
            {"kind": kind, "allowed": sorted(_ADAPTERS)},
        )
    return adapter_class(registration)


__all__ = ["build_adapter"]
