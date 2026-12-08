"""Local test doubles for the frozen Milestone 1/3/4 boundaries.

These fakes implement only the public dictionary contracts.  They never import
a sibling component, and they are never used by production code.
"""

from __future__ import annotations

import copy
import json
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_PATH = REPO_ROOT / "docs" / "data" / "parallel-v1.fixture.json"
MAX_AUDIO_BYTES = 25 * 1024 * 1024
ALLOWED_AUDIO_TYPES = {"audio/webm", "audio/ogg", "audio/mp4", "audio/wav"}
RECORD_KINDS = {
    "annotation",
    "finding_review",
    "error_event",
    "validation_report",
    "harness_run",
}
EXPORT_PURPOSES = {"annotation_only", "failure_analysis", "robot_action_candidate"}


def load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def domain_error(code: str, message: str, details: Any = None) -> ValueError:
    return ValueError({"code": code, "message": message, "details": details or {}})


def base_mime(content_type: str | None) -> str:
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()


class FakePipeline:
    """In-memory implementation of the Milestone 1 public boundary."""

    def __init__(self, bundle: dict[str, Any] | None = None):
        self.bundle = copy.deepcopy(bundle if bundle is not None else load_fixture()["episode_bundle"])
        self.records: dict[str, dict[str, dict[str, Any]]] = {self.bundle["episode_key"]: {}}
        self.media: dict[str, tuple[Path, str]] = {}
        self.audio_writes: list[dict[str, Any]] = []
        self.record_writes: list[dict[str, Any]] = []
        self.exports: dict[str, dict[str, Any]] = {}
        self.tempdir = Path(tempfile.mkdtemp(prefix="episode-review-test-"))
        self._media_counter = 0

    # -- helpers ---------------------------------------------------------
    def register_media(self, media_id: str, content: bytes, content_type: str) -> Path:
        path = self.tempdir / f"{media_id}.bin"
        path.write_bytes(content)
        self.media[media_id] = (path, content_type)
        return path

    def seed_record(self, record: dict[str, Any]) -> dict[str, Any]:
        key = record["episode_key"]
        self.records.setdefault(key, {})[record["record_id"]] = copy.deepcopy(record)
        return copy.deepcopy(record)

    def latest(self, episode_key: str, record_id: str) -> dict[str, Any] | None:
        record = self.records.get(episode_key, {}).get(record_id)
        return copy.deepcopy(record) if record is not None else None

    # -- frozen boundary -------------------------------------------------
    def list_episodes(self) -> list[dict[str, Any]]:
        task = self.bundle.get("task") or {}
        return [
            {
                "episode_key": self.bundle["episode_key"],
                "source_id": self.bundle["source"]["source_id"],
                "task_text": task.get("text"),
                "duration_s": self.bundle.get("duration_s"),
                "outcome": self.bundle.get("outcome"),
            }
        ]

    def get_episode(self, episode_key: str) -> dict[str, Any]:
        if episode_key != self.bundle["episode_key"]:
            raise domain_error("not_found", f"Episode '{episode_key}' was not found.", {"episode_key": episode_key})
        return copy.deepcopy(self.bundle)

    def get_records(self, episode_key: str) -> list[dict[str, Any]]:
        if episode_key != self.bundle["episode_key"]:
            raise domain_error("not_found", f"Episode '{episode_key}' was not found.", {"episode_key": episode_key})
        return [copy.deepcopy(record) for record in self.records.get(episode_key, {}).values()]

    def _validate_annotation_payload(self, payload: dict[str, Any]) -> None:
        interval = payload.get("interval")
        if interval is None:
            return
        if not isinstance(interval, dict):
            raise domain_error("invalid_record", "interval must be an object or null.", {})
        start = interval.get("start_s")
        end = interval.get("end_s")
        for name, value in (("start_s", start), ("end_s", end)):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise domain_error("invalid_record", f"interval.{name} must be numeric.", {"field": name})
            if value != value or value in (float("inf"), float("-inf")):
                raise domain_error("invalid_record", f"interval.{name} must be finite.", {"field": name})
        duration = self.bundle.get("duration_s")
        if duration is None:
            raise domain_error(
                "invalid_record",
                "Timed annotations require a bounded episode duration.",
                {"duration_s": duration},
            )
        if not (0 <= start < end <= duration):
            raise domain_error(
                "invalid_record",
                "Interval must satisfy 0 <= start_s < end_s <= duration_s.",
                {"start_s": start, "end_s": end, "duration_s": duration},
            )

    def save_record(
        self,
        kind: str,
        record_id: str,
        episode_key: str,
        payload: dict[str, Any],
        expected_revision: int,
    ) -> dict[str, Any]:
        if episode_key != self.bundle["episode_key"]:
            raise domain_error("not_found", f"Episode '{episode_key}' was not found.", {"episode_key": episode_key})
        if kind not in RECORD_KINDS:
            raise domain_error("invalid_record", f"Unsupported record kind '{kind}'.", {"kind": kind})
        if not isinstance(payload, dict):
            raise domain_error("invalid_record", "payload must be an object.", {})
        if kind == "annotation":
            self._validate_annotation_payload(payload)
        current = self.records.setdefault(episode_key, {}).get(record_id)
        if expected_revision == 0:
            if current is not None:
                raise domain_error(
                    "revision_conflict",
                    "A record with this ID already exists.",
                    {"record_id": record_id, "current_revision": current["revision"]},
                )
            revision = 1
        else:
            if current is None or current["revision"] != expected_revision:
                raise domain_error(
                    "revision_conflict",
                    "Expected revision does not match the latest record.",
                    {
                        "record_id": record_id,
                        "expected_revision": expected_revision,
                        "current_revision": current["revision"] if current else None,
                    },
                )
            revision = expected_revision + 1
        record = {
            "schema_version": "rebot.parallel/1",
            "kind": kind,
            "record_id": record_id,
            "revision": revision,
            "episode_key": episode_key,
            "payload": copy.deepcopy(payload),
        }
        self.records[episode_key][record_id] = record
        self.record_writes.append({"kind": kind, "record_id": record_id, "expected_revision": expected_revision})
        return copy.deepcopy(record)

    def put_audio(self, episode_key: str, content: bytes, content_type: str) -> dict[str, Any]:
        if episode_key != self.bundle["episode_key"]:
            raise domain_error("not_found", f"Episode '{episode_key}' was not found.", {"episode_key": episode_key})
        if base_mime(content_type) not in ALLOWED_AUDIO_TYPES:
            raise domain_error(
                "unsupported_media", "Audio content type is not supported.", {"content_type": content_type}
            )
        if not content:
            raise domain_error("invalid_record", "Audio upload is empty.", {})
        if len(content) > MAX_AUDIO_BYTES:
            raise domain_error("payload_too_large", "Audio upload is too large.", {"limit_bytes": MAX_AUDIO_BYTES})
        self._media_counter += 1
        media_id = f"audio-{self._media_counter}"
        path = self.tempdir / f"{media_id}.webm"
        path.write_bytes(content)
        self.media[media_id] = (path, content_type)
        result = {"media_id": media_id, "content_type": content_type, "byte_length": len(content)}
        self.audio_writes.append({"episode_key": episode_key, **result})
        return result

    def resolve_media(self, media_id: str) -> dict[str, Any]:
        if "/" in media_id or "\\" in media_id or media_id in {".", ".."}:
            raise domain_error("unsafe_path", "Media ID is not registered.", {"media_id": media_id})
        item = self.media.get(media_id)
        if item is None:
            raise domain_error("not_found", "Media was not found.", {"media_id": media_id})
        path, content_type = item
        return {"path": str(path), "content_type": content_type}

    def _selection(self, episode_key: str, purpose: str) -> dict[str, Any]:
        if episode_key != self.bundle["episode_key"]:
            raise domain_error("not_found", f"Episode '{episode_key}' was not found.", {"episode_key": episode_key})
        if purpose not in EXPORT_PURPOSES:
            raise domain_error("unsupported_export", f"Unsupported export purpose '{purpose}'.", {"purpose": purpose})

        included: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        for record in self.records.get(episode_key, {}).values():
            if record["kind"] != "annotation":
                if purpose == "failure_analysis" and record["kind"] == "error_event":
                    included.append(
                        {"kind": record["kind"], "record_id": record["record_id"], "revision": record["revision"]}
                    )
                continue
            review_state = record["payload"].get("review_state")
            if review_state == "approved":
                included.append({"kind": "annotation", "record_id": record["record_id"], "revision": record["revision"]})
            else:
                excluded.append(
                    {
                        "kind": "annotation",
                        "record_id": record["record_id"],
                        "revision": record["revision"],
                        "reasons": [
                            {
                                "code": "unreviewed" if review_state == "unreviewed" else "rejected",
                                "message": "Only approved annotation revisions are exported.",
                            }
                        ],
                    }
                )

        eligibility_reasons = []
        if purpose == "robot_action_candidate":
            eligibility_reasons.append(
                {"code": "native_conversion_deferred", "message": "Robot-action conversion is not implemented."}
            )
        return {
            "schema_version": "rebot.parallel/1",
            "purpose": purpose,
            "episode_key": episode_key,
            "included_records": included,
            "excluded_records": excluded,
            "source_ref": copy.deepcopy(self.bundle["source"]),
            "asset_refs": [
                {"media_id": camera["media_id"], "role": "source_video", "availability": camera["availability"]}
                for camera in self.bundle.get("cameras", [])
            ],
            "limitations": [{"code": "metadata_only", "message": "Camera timing is metadata-only."}],
            "eligibility": {
                "status": "blocked" if eligibility_reasons else "undecided",
                "purpose": purpose,
                "reasons": eligibility_reasons,
                "robot_action_candidate": False,
            },
        }

    def preview_export(self, episode_key: str, purpose: str) -> dict[str, Any]:
        result = self._selection(episode_key, purpose)
        result.update({"export_id": None, "manifest_media_id": None, "manifest_path": None})
        return result

    def export_episode(self, episode_key: str, purpose: str) -> dict[str, Any]:
        result = self._selection(episode_key, purpose)
        self._media_counter += 1
        export_id = f"export-{self._media_counter}"
        media_id = f"manifest-{self._media_counter}"
        path = self.tempdir / f"{media_id}.json"
        path.write_text(json.dumps({"export_id": export_id, "purpose": purpose}), encoding="utf-8")
        self.media[media_id] = (path, "application/json")
        result.update(
            {
                "export_id": export_id,
                "manifest_media_id": media_id,
                "manifest_path": str(path),
            }
        )
        archived = []
        for ref in result["included_records"]:
            record = self.records.get(episode_key, {}).get(ref["record_id"])
            if record is not None and record["revision"] == ref["revision"]:
                archived.append(copy.deepcopy(record))
        manifest = {
            "schema_version": "rebot.parallel/1",
            "export_id": export_id,
            "purpose": purpose,
            "episode_key": episode_key,
            "included_records": copy.deepcopy(result["included_records"]),
            "archived_records": copy.deepcopy(archived),
            "manifest_path": str(path),
        }
        self.exports[export_id] = {
            "manifest": manifest,
            "records": archived,
            "assets": copy.deepcopy(result["asset_refs"]),
        }
        return result

    def reopen_export(self, export_id: str) -> dict[str, Any]:
        payload = self.exports.get(export_id) if isinstance(export_id, str) else None
        if payload is None:
            raise domain_error("not_found", "unknown export_id", {"export_id": export_id})
        return copy.deepcopy(payload)


class FakeValidator:
    def __init__(self, report: dict[str, Any] | None = None, error: Exception | None = None):
        self.report = report
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def __call__(self, bundle: dict[str, Any], config: dict[str, Any] | None) -> dict[str, Any]:
        self.calls.append({"bundle": copy.deepcopy(bundle), "config": copy.deepcopy(config)})
        if self.error is not None:
            raise self.error
        report = copy.deepcopy(self.report) if self.report is not None else {
            "schema_version": "rebot.validation/1",
            "run_id": "validation-test-1",
            "episode_key": bundle["episode_key"],
            "integrity_status": "pass",
            "outcome": "unknown",
            "training_eligibility": "undecided",
            "checks": [
                {
                    "check_id": "schema",
                    "required": True,
                    "state": "evaluated",
                    "severity": "pass",
                    "reason": "Envelope is valid.",
                    "metrics": {},
                    "findings": [],
                }
            ],
        }
        if config and isinstance(config.get("run_id"), str):
            report["run_id"] = config["run_id"]
        return report


class FakeHarness:
    def __init__(self, error: Exception | None = None):
        self.error = error
        self.calls: list[dict[str, Any]] = []

    def __call__(
        self,
        request: dict[str, Any],
        bundle: dict[str, Any] | None = None,
        annotations: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        self.calls.append(
            {
                "request": copy.deepcopy(request),
                "bundle": copy.deepcopy(bundle),
                "annotations": copy.deepcopy(annotations),
            }
        )
        if self.error is not None:
            raise self.error
        if request.get("mode") != "mock":
            raise domain_error("invalid_record", "Only mock mode is accepted.", {"mode": request.get("mode")})
        run_id = request.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise domain_error("invalid_record", "run_id is required.", {})

        instruction_ref = request.get("instruction_ref")
        if instruction_ref is not None:
            matches = [
                record
                for record in annotations or []
                if record["kind"] == "annotation"
                and record["record_id"] == instruction_ref.get("record_id")
                and record["revision"] == instruction_ref.get("revision")
                and record["payload"].get("review_state") == "approved"
            ]
            if not matches:
                raise domain_error(
                    "invalid_record",
                    "instruction_ref does not identify an approved annotation revision.",
                    {"instruction_ref": instruction_ref},
                )

        return {
            "schema_version": "rebot.parallel/1",
            "run_id": run_id,
            "episode_key": bundle["episode_key"] if bundle else None,
            "mode": "mock",
            "instruction_ref": copy.deepcopy(instruction_ref),
            "plan": {
                "schema_version": "rebot.task-plan/0.1",
                "request_id": run_id,
                "plan_id": f"{run_id}-plan",
                "plan_revision": 1,
                "producer_ref": {"kind": "deterministic_template", "revision": "template-v1"},
                "original_prompt": request.get("prompt"),
                "status": "needs_grounding",
                "steps": [],
            },
            "action_validation": {"state": "skipped", "reasons": []},
            "mock_action": None,
            "execution_allowed": False,
            "blockers": [{"code": "needs_grounding", "message": "No scene grounding is available."}],
        }


def _default_report(episode_key: str, run_id: str) -> dict[str, Any]:
    return {
        "schema_version": "rebot.validation/1",
        "run_id": run_id,
        "episode_key": episode_key,
        "integrity_status": "pass",
        "outcome": "unknown",
        "training_eligibility": "undecided",
        "checks": [
            {
                "check_id": "schema",
                "required": True,
                "state": "evaluated",
                "severity": "pass",
                "reason": "Envelope is valid.",
                "metrics": {},
                "findings": [],
            }
        ],
    }


class FakeFaultRunner:
    def __init__(
        self,
        result: dict[str, Any] | None = None,
        error: Exception | None = None,
        mutate_bundle: bool = False,
    ):
        self.result = result
        self.error = error
        self.mutate_bundle = mutate_bundle
        self.calls: list[dict[str, Any]] = []

    def __call__(self, bundle: dict[str, Any], config: dict[str, Any] | None) -> dict[str, Any]:
        episode_key = bundle.get("episode_key")
        self.calls.append({"bundle": copy.deepcopy(bundle), "config": copy.deepcopy(config)})
        if self.error is not None:
            raise self.error
        run_id = "fault-suite-test-1"
        if config and isinstance(config.get("run_id"), str):
            run_id = config["run_id"]
        if self.result is not None:
            result = copy.deepcopy(self.result)
        else:
            cases = [
                {
                    "case_id": "duplicate-timestamp",
                    "expected_code": "timing.non_monotonic",
                    "injected_sample_ids": ["state-1"],
                    "observed_codes": ["timing.non_monotonic"],
                    "outcome": "detected",
                    "reason": "detected on the injected sample",
                    "report": _default_report(episode_key, f"{run_id}:duplicate-timestamp"),
                },
                {
                    "case_id": "wire-null-action",
                    "expected_code": "finite.invalid_action",
                    "injected_sample_ids": ["action-0"],
                    "observed_codes": ["finite.invalid_action"],
                    "outcome": "detected",
                    "reason": "detected on the injected sample",
                    "report": _default_report(episode_key, f"{run_id}:wire-null-action"),
                },
                {
                    "case_id": "truncated-action-vector",
                    "expected_code": "schema.invalid_shape",
                    "injected_sample_ids": ["action-0"],
                    "observed_codes": ["schema.invalid_shape"],
                    "outcome": "detected",
                    "reason": "detected on the injected sample",
                    "report": _default_report(episode_key, f"{run_id}:truncated-action-vector"),
                },
            ]
            result = {
                "schema_version": "rebot.validation-faults/1",
                "run_id": run_id,
                "episode_key": episode_key,
                "test_mode": "controlled_faults",
                "baseline_report": _default_report(episode_key, f"{run_id}:baseline"),
                "cases": cases,
                "summary": {
                    "eligible": 3,
                    "detected": 3,
                    "missed": 0,
                    "skipped": 0,
                    "errors": 0,
                },
                "training_eligible": False,
            }
        if self.mutate_bundle:
            bundle["duration_s"] = 999.0
            bundle["streams"] = {}
        return result
