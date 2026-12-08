"""Rebot annotation data pipeline (Milestone 1).

Public entry point: :class:`data_pipeline.service.PipelineService`.
The shared record boundary is ``rebot.parallel/1`` (see docs/data).
"""

from .records import SCHEMA_VERSION

__all__ = [
    "SCHEMA_VERSION",
    "PipelineService",
    "EXPORT_PURPOSES",
    "build_export",
    "load_manifest",
    "rebind_manifest",
    "reopen_export",
]


def __getattr__(name):
    if name == "PipelineService":
        from .service import PipelineService

        return PipelineService
    if name in ("EXPORT_PURPOSES", "MAX_AUDIO_BYTES", "AUDIO_BASE_TYPES"):
        from . import service

        return getattr(service, name)
    if name in ("build_export", "load_manifest", "rebind_manifest", "reopen_export"):
        from . import exports

        return getattr(exports, name)
    raise AttributeError(name)
