"""Local FastAPI workbench for episode review.

The application is intentionally a thin HTTP projection of the frozen
``rebot.parallel/1`` boundary.  Every real data operation is delegated to the
injected pipeline; validation and harness execution are optional injected
services.  Tests use local fakes, while ``run.py`` composes the real siblings.
"""

from __future__ import annotations

import copy
import json
import logging
import os
import re
from pathlib import Path
from typing import Any, Awaitable, Callable
from urllib.parse import urlsplit

from fastapi import FastAPI, File, Request, UploadFile
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

LOGGER = logging.getLogger("episode_review")

SCHEMA_VERSION = "rebot.parallel/1"
MAX_AUDIO_BYTES = 25 * 1024 * 1024
MAX_MULTIPART_OVERHEAD = 1024 * 1024
MAX_JSON_BYTES = 4 * 1024 * 1024
MAX_CONTENT_TYPE_LENGTH = 256
ALLOWED_AUDIO_TYPES = {
    "audio/webm",
    "audio/ogg",
    "audio/mp4",
    "audio/wav",
}
RECORD_KINDS = {
    "annotation",
    "finding_review",
    "error_event",
    "validation_report",
    "harness_run",
}
IMMUTABLE_EVIDENCE_KINDS = {"validation_report", "harness_run"}
CHECK_STATES = {"evaluated", "skipped", "error"}
CHECK_SEVERITIES = {"pass", "warn", "fail", None}
INTEGRITY_STATES = {"pass", "warn", "fail", "incomplete"}
OUTCOMES = {"success", "failure", "unknown"}
ACTION_VALIDATION_STATES = {"skipped", "valid", "rejected"}
FAULT_OUTCOMES = {"detected", "missed", "skipped", "error"}
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_MEDIA_TYPE_PREFIX_RE = re.compile(r"^[A-Za-z0-9!#$&^_.+*-]+/[A-Za-z0-9!#$&^_.+*-]+")
_URLSAFE_ID_RE = re.compile(r"^[A-Za-z0-9._~-]{1,200}$")
STATIC_DIR = Path(__file__).resolve().parent / "static"

_ERROR_STATUS = {
    "not_found": 404,
    "revision_conflict": 409,
    "payload_too_large": 413,
    "unsafe_path": 403,
    "unavailable": 503,
}


class ApiError(Exception):
    """Route-level error carrying the frozen error wire shape."""

    def __init__(self, code: str, message: str, details: Any = None, status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details if details is not None else {}
        self.status_code = status_code if status_code is not None else _ERROR_STATUS.get(code, 422)


def _error_body(code: str, message: str, details: Any = None) -> dict[str, Any]:
    return {"error": {"code": code, "message": message, "details": details if details is not None else {}}}


def _json_response(code: str, message: str, details: Any = None, status_code: int | None = None) -> JSONResponse:
    status = status_code if status_code is not None else _ERROR_STATUS.get(code, 422)
    return JSONResponse(jsonable_encoder(_error_body(code, message, details)), status_code=status)


def _domain_error(exc: ValueError) -> ApiError | None:
    """Translate a pipeline/checker/harness ``ValueError(dict)`` domain error."""
    if not exc.args:
        return None
    first = exc.args[0]
    if not isinstance(first, dict):
        return None
    code = first.get("code")
    message = first.get("message")
    if not isinstance(code, str) or not isinstance(message, str):
        return None
    return ApiError(code, message, first.get("details"))


def _host_without_port(value: str) -> tuple[str, str | None]:
    """Return (hostname, port-or-None) for a Host/Origin authority string."""
    value = value.strip()
    if not value:
        return "", None
    if value.startswith("["):
        end = value.find("]")
        if end == -1:
            return value.lower(), None
        host = value[1:end].lower()
        rest = value[end + 1 :]
        if rest.startswith(":") and rest[1:].isdigit():
            return host, rest[1:]
        return host, None
    if ":" in value:
        host, _, port = value.rpartition(":")
        if port.isdigit():
            return host.lower(), port
    return value.lower(), None


def _is_loopback_authority(authority: str) -> bool:
    host, _ = _host_without_port(authority)
    return host in LOOPBACK_HOSTS


def _check_request_host(request: Request) -> None:
    """Reject requests whose Host header is not a loopback authority."""
    host_header = request.headers.get("host", "")
    host_name, _ = _host_without_port(host_header)
    if host_name not in LOOPBACK_HOSTS:
        raise ApiError(
            "unsafe_origin",
            "Requests are only accepted from a loopback host.",
            {"host": host_header or None},
            403,
        )


def _check_write_origin(request: Request) -> None:
    """Reject non-loopback Host and cross-origin state-changing requests."""
    host_header = request.headers.get("host", "")
    host_name, host_port = _host_without_port(host_header)
    if host_name not in LOOPBACK_HOSTS:
        raise ApiError(
            "unsafe_origin",
            "State-changing requests are only accepted from a loopback host.",
            {"host": host_header or None},
            403,
        )

    origin = request.headers.get("origin")
    if origin is None:
        return
    try:
        parsed = urlsplit(origin)
        origin_host_value = parsed.hostname
        parsed_port = parsed.port
    except ValueError:
        raise ApiError("unsafe_origin", "Origin is not an allowed loopback origin.", {"origin": origin}, 403)
    if (
        parsed.scheme not in {"http", "https"}
        or origin_host_value is None
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in {"", "/"}
        or parsed.query
        or parsed.fragment
    ):
        raise ApiError("unsafe_origin", "Origin is not an allowed loopback origin.", {"origin": origin}, 403)

    origin_host = origin_host_value.lower()
    request_scheme = request.url.scheme.lower()
    default_port = "443" if request_scheme == "https" else "80"
    origin_port = str(parsed_port) if parsed_port is not None else default_port
    expected_port = host_port or default_port
    if (
        origin_host != host_name
        or origin_host not in LOOPBACK_HOSTS
        or parsed.scheme.lower() != request_scheme
        or origin_port != expected_port
    ):
        raise ApiError("unsafe_origin", "Origin is not an allowed loopback origin.", {"origin": origin}, 403)


def _reject_json_constant(token: str) -> Any:
    """Reject the non-standard NaN/Infinity literals Python's json accepts."""
    raise ValueError(f"non-finite JSON constant {token}")


async def _read_json_object(request: Request) -> dict[str, Any]:
    declared = request.headers.get("content-length")
    if declared is not None:
        try:
            declared_length = int(declared)
        except ValueError:
            raise ApiError("invalid_request", "Content-Length must be an integer.", {})
        if declared_length < 0:
            raise ApiError("invalid_request", "Content-Length must not be negative.", {})
        if declared_length > MAX_JSON_BYTES:
            raise ApiError(
                "payload_too_large",
                f"JSON request body exceeds the {MAX_JSON_BYTES} byte limit.",
                {"limit_bytes": MAX_JSON_BYTES},
            )

    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_JSON_BYTES:
            raise ApiError(
                "payload_too_large",
                f"JSON request body exceeds the {MAX_JSON_BYTES} byte limit.",
                {"limit_bytes": MAX_JSON_BYTES},
            )
        chunks.append(chunk)

    raw = b"".join(chunks)
    if not raw:
        raise ApiError("invalid_request", "Request body must be valid JSON.", {})
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ApiError("invalid_request", "Request body must be UTF-8 JSON.", {})
    try:
        body = json.loads(text, parse_constant=_reject_json_constant)
    except (json.JSONDecodeError, ValueError):
        raise ApiError(
            "invalid_request",
            "Request body must be valid JSON without NaN or Infinity.",
            {},
        )
    if not isinstance(body, dict):
        raise ApiError("invalid_request", "Request body must be a JSON object.", {})
    return body


def _require_str(value: Any, field: str, *, allow_empty: bool = False) -> str:
    if not isinstance(value, str) or (not allow_empty and not value):
        raise ApiError("invalid_record", f"'{field}' must be a non-empty string.", {"field": field})
    return value


def _require_int(value: Any, field: str, *, minimum: int = 0) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < minimum:
        raise ApiError(
            "invalid_record",
            f"'{field}' must be an integer >= {minimum}.",
            {"field": field},
        )
    return value


def _validate_record_payload(payload: Any, kind: str) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ApiError("invalid_record", "'payload' must be a JSON object.", {"field": "payload"})
    if kind == "annotation":
        for field in (
            "annotation_kind",
            "text",
            "outcome",
            "review_state",
            "author",
        ):
            if field not in payload:
                raise ApiError(
                    "invalid_record",
                    f"Annotation payload is missing '{field}'.",
                    {"field": field},
                )
    return payload


def _is_path_field(key: Any) -> bool:
    if not isinstance(key, str):
        return False
    lowered = key.lower()
    return lowered == "path" or lowered == "manifest_path" or lowered.endswith("_path")


def _scrub_export(result: Any) -> Any:
    """Recursively remove resolved filesystem paths from export responses."""
    if isinstance(result, dict):
        return {
            key: (None if _is_path_field(key) else _scrub_export(value))
            for key, value in result.items()
        }
    if isinstance(result, list):
        return [_scrub_export(item) for item in result]
    return result


def _content_type_is_header_safe(content_type: Any) -> bool:
    if not isinstance(content_type, str):
        return False
    if not content_type or len(content_type) > MAX_CONTENT_TYPE_LENGTH:
        return False
    return all(0x20 <= ord(character) <= 0x7E for character in content_type)


def _safe_media_type(content_type: Any) -> str:
    """Return a header-safe media type, dropping unsafe parameters/suffixes."""
    if isinstance(content_type, str):
        candidate = content_type.strip()
        if _content_type_is_header_safe(candidate):
            if _MEDIA_TYPE_PREFIX_RE.match(candidate):
                return candidate
        else:
            match = _MEDIA_TYPE_PREFIX_RE.match(candidate)
            if match is not None:
                return match.group(0)
    return "application/octet-stream"


def _assure_json_finite(value: Any, label: str) -> None:
    try:
        json.dumps(value, allow_nan=False)
    except (TypeError, ValueError):
        raise ApiError(
            "invalid_record",
            f"{label} must contain only JSON-compatible finite values.",
            {},
        )


def _validate_validation_report(report: dict[str, Any], episode_key: str) -> str:
    report_schema = report.get("schema_version")
    if not isinstance(report_schema, str) or not report_schema:
        raise ApiError(
            "invalid_record",
            "Validation report is missing schema_version.",
            {"schema_version": report_schema},
        )
    run_id = report.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise ApiError("invalid_record", "Validation report is missing run_id.", {})
    if report.get("episode_key") != episode_key:
        raise ApiError(
            "invalid_record",
            "Validation report episode_key does not match the requested episode.",
            {"episode_key": report.get("episode_key")},
        )
    if report.get("integrity_status") not in INTEGRITY_STATES:
        raise ApiError(
            "invalid_record",
            "Validation report has an invalid integrity_status.",
            {"integrity_status": report.get("integrity_status")},
        )
    if report.get("outcome") not in OUTCOMES:
        raise ApiError(
            "invalid_record",
            "Validation report has an invalid outcome.",
            {"outcome": report.get("outcome")},
        )
    if report.get("training_eligibility") != "undecided":
        raise ApiError(
            "invalid_record",
            "Validation report must keep training_eligibility='undecided' in this release.",
            {"training_eligibility": report.get("training_eligibility")},
        )
    checks = report.get("checks")
    if not isinstance(checks, list):
        raise ApiError("invalid_record", "Validation report 'checks' must be a list.", {})
    for index, check in enumerate(checks):
        if not isinstance(check, dict):
            raise ApiError(
                "invalid_record",
                "Each validation check must be an object.",
                {"check_index": index},
            )
        check_id = check.get("check_id")
        if not isinstance(check_id, str) or not check_id:
            raise ApiError(
                "invalid_record",
                "Each validation check requires a non-empty check_id.",
                {"check_index": index},
            )
        if not isinstance(check.get("required"), bool):
            raise ApiError(
                "invalid_record",
                "Validation check 'required' must be a boolean.",
                {"check_index": index, "check_id": check_id},
            )
        if check.get("state") not in CHECK_STATES:
            raise ApiError(
                "invalid_record",
                "Validation check has an invalid state.",
                {"check_index": index, "check_id": check_id, "state": check.get("state")},
            )
        if "severity" not in check or check.get("severity") not in CHECK_SEVERITIES:
            raise ApiError(
                "invalid_record",
                "Validation check has an invalid severity.",
                {"check_index": index, "check_id": check_id, "severity": check.get("severity")},
            )
        reason = check.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise ApiError(
                "invalid_record",
                "Validation check 'reason' must be a string or null.",
                {"check_index": index, "check_id": check_id},
            )
        if not isinstance(check.get("metrics"), dict):
            raise ApiError(
                "invalid_record",
                "Validation check 'metrics' must be an object.",
                {"check_index": index, "check_id": check_id},
            )
        if not isinstance(check.get("findings"), list):
            raise ApiError(
                "invalid_record",
                "Validation check 'findings' must be a list.",
                {"check_index": index, "check_id": check_id},
            )
    _assure_json_finite(report, "Validation report")
    return run_id


def _validate_harness_run(run: dict[str, Any], episode_key: str, request: dict[str, Any]) -> str:
    if run.get("schema_version") != SCHEMA_VERSION:
        raise ApiError(
            "invalid_record",
            "Harness run has an unsupported schema_version.",
            {"schema_version": run.get("schema_version")},
        )
    run_id = run.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise ApiError("invalid_record", "Harness run is missing run_id.", {})
    request_run_id = request.get("run_id")
    if isinstance(request_run_id, str) and request_run_id and request_run_id != run_id:
        raise ApiError(
            "invalid_record",
            "Harness run_id does not match the request run_id.",
            {"run_id": run_id, "request_run_id": request_run_id},
        )
    if run.get("episode_key") != episode_key:
        raise ApiError(
            "invalid_record",
            "Harness run episode_key does not match the requested episode.",
            {"episode_key": run.get("episode_key")},
        )
    if run.get("mode") != "mock":
        raise ApiError("invalid_record", "Only mock harness runs are accepted.", {"mode": run.get("mode")})
    if "instruction_ref" not in run:
        raise ApiError("invalid_record", "Harness run is missing instruction_ref.", {})
    instruction_ref = run.get("instruction_ref")
    if instruction_ref is not None and not isinstance(instruction_ref, dict):
        raise ApiError("invalid_record", "Harness instruction_ref must be an object or null.", {})
    if not isinstance(run.get("plan"), dict):
        raise ApiError("invalid_record", "Harness run 'plan' must be an object.", {})
    action_validation = run.get("action_validation")
    if not isinstance(action_validation, dict):
        raise ApiError("invalid_record", "Harness run 'action_validation' must be an object.", {})
    if action_validation.get("state") not in ACTION_VALIDATION_STATES:
        raise ApiError(
            "invalid_record",
            "Harness action_validation has an invalid state.",
            {"state": action_validation.get("state")},
        )
    if not isinstance(action_validation.get("reasons"), list):
        raise ApiError("invalid_record", "Harness action_validation 'reasons' must be a list.", {})
    if "mock_action" not in run:
        raise ApiError("invalid_record", "Harness run is missing mock_action.", {})
    mock_action = run.get("mock_action")
    if mock_action is not None and not isinstance(mock_action, dict):
        raise ApiError("invalid_record", "Harness mock_action must be an object or null.", {})
    if run.get("execution_allowed") is not False:
        raise ApiError(
            "invalid_record",
            "Harness runs must report execution_allowed=false.",
            {"execution_allowed": run.get("execution_allowed")},
        )
    blockers = run.get("blockers")
    if not isinstance(blockers, list):
        raise ApiError("invalid_record", "Harness run 'blockers' must be a list.", {})
    for index, blocker in enumerate(blockers):
        if (
            not isinstance(blocker, dict)
            or not isinstance(blocker.get("code"), str)
            or not isinstance(blocker.get("message"), str)
        ):
            raise ApiError(
                "invalid_record",
                "Each harness blocker must contain string code and message fields.",
                {"blocker_index": index},
            )
    _assure_json_finite(run, "Harness run")
    return run_id


def _validate_fault_suite(result: dict[str, Any], episode_key: str) -> str:
    schema = result.get("schema_version")
    if not isinstance(schema, str) or not schema:
        raise ApiError("invalid_record", "Fault suite result is missing schema_version.", {})
    run_id = result.get("run_id")
    if not isinstance(run_id, str) or not run_id:
        raise ApiError("invalid_record", "Fault suite result is missing run_id.", {})
    if result.get("episode_key") != episode_key:
        raise ApiError(
            "invalid_record",
            "Fault suite episode_key does not match the requested episode.",
            {"episode_key": result.get("episode_key")},
        )
    if result.get("test_mode") != "controlled_faults":
        raise ApiError(
            "invalid_record",
            "Fault suite must report test_mode='controlled_faults'.",
            {"test_mode": result.get("test_mode")},
        )
    baseline = result.get("baseline_report")
    if not isinstance(baseline, dict):
        raise ApiError("invalid_record", "Fault suite baseline_report must be an object.", {})
    _validate_validation_report(baseline, episode_key)

    cases = result.get("cases")
    if not isinstance(cases, list):
        raise ApiError("invalid_record", "Fault suite 'cases' must be a list.", {})
    derived = {"detected": 0, "missed": 0, "skipped": 0, "errors": 0}
    outcome_key = {
        "detected": "detected",
        "missed": "missed",
        "skipped": "skipped",
        "error": "errors",
    }
    for index, case in enumerate(cases):
        if not isinstance(case, dict):
            raise ApiError(
                "invalid_record",
                "Each fault case must be an object.",
                {"case_index": index},
            )
        for field in ("case_id", "expected_code"):
            if not isinstance(case.get(field), str) or not case.get(field):
                raise ApiError(
                    "invalid_record",
                    f"Each fault case requires a non-empty {field}.",
                    {"case_index": index, "field": field},
                )
        injected = case.get("injected_sample_ids")
        if not isinstance(injected, list) or not all(isinstance(item, str) for item in injected):
            raise ApiError(
                "invalid_record",
                "Fault case injected_sample_ids must be a list of strings.",
                {"case_index": index},
            )
        observed = case.get("observed_codes")
        if not isinstance(observed, list) or not all(isinstance(item, str) for item in observed):
            raise ApiError(
                "invalid_record",
                "Fault case observed_codes must be a list of strings.",
                {"case_index": index},
            )
        outcome = case.get("outcome")
        if outcome not in FAULT_OUTCOMES:
            raise ApiError(
                "invalid_record",
                "Fault case has an invalid outcome.",
                {"case_index": index, "outcome": outcome},
            )
        derived[outcome_key[outcome]] += 1
        reason = case.get("reason")
        if reason is not None and not isinstance(reason, str):
            raise ApiError(
                "invalid_record",
                "Fault case 'reason' must be a string or null.",
                {"case_index": index},
            )
        case_report = case.get("report")
        if case_report is not None:
            if not isinstance(case_report, dict):
                raise ApiError(
                    "invalid_record",
                    "Fault case 'report' must be an object or null.",
                    {"case_index": index},
                )
            _validate_validation_report(case_report, episode_key)

    summary = result.get("summary")
    if not isinstance(summary, dict):
        raise ApiError("invalid_record", "Fault suite 'summary' must be an object.", {})
    expected_summary = {
        "eligible": derived["detected"] + derived["missed"],
        **derived,
    }
    for field, expected in expected_summary.items():
        value = summary.get(field)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ApiError(
                "invalid_record",
                f"Fault suite summary.{field} must be a non-negative integer.",
                {"field": field},
            )
        if value != expected:
            raise ApiError(
                "invalid_record",
                f"Fault suite summary.{field} does not match its cases.",
                {"field": field, "reported": value, "derived": expected},
            )
    if result.get("training_eligible") is not False:
        raise ApiError(
            "invalid_record",
            "Fault suite must report training_eligible=false.",
            {"training_eligible": result.get("training_eligible")},
        )
    _assure_json_finite(result, "Fault suite result")
    return run_id


def _base_mime(content_type: str | None) -> str:
    if not content_type:
        return ""
    return content_type.split(";", 1)[0].strip().lower()


def _media_id_is_safe(media_id: str) -> bool:
    if not media_id or "\x00" in media_id:
        return False
    if "/" in media_id or "\\" in media_id:
        return False
    if media_id in {".", ".."} or ".." in media_id.split("/"):
        return False
    return True


def _export_id_is_safe(export_id: str) -> bool:
    return (
        isinstance(export_id, str)
        and export_id not in {".", ".."}
        and _URLSAFE_ID_RE.match(export_id) is not None
    )


class _RangeCorrectedFileResponse(FileResponse):
    """Fix Starlette 0.41.x multi-range responses.

    That release writes ``multipart/byteranges`` into ``Content-Range`` while
    leaving the original media type in ``Content-Type``.  Browsers then cannot
    parse the multipart body.  Move the boundary value to the correct header.
    """

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        async def corrected_send(message: dict[str, Any]) -> None:
            if message.get("type") == "http.response.start":
                raw_headers = message.get("headers", [])
                multipart_value = next(
                    (
                        value
                        for name, value in raw_headers
                        if name.lower() == b"content-range"
                        and value.lower().startswith(b"multipart/byteranges")
                    ),
                    None,
                )
                if multipart_value is not None:
                    headers = [
                        (name, value)
                        for name, value in raw_headers
                        if name.lower() not in {b"content-range", b"content-type"}
                    ]
                    headers.append((b"content-type", multipart_value))
                    message = {**message, "headers": headers}
            await send(message)

        await super().__call__(scope, receive, corrected_send)


class _AudioBodyLimitMiddleware:
    """Bound audio request bodies before multipart parsing can spool them."""

    def __init__(self, app: Any):
        self.app = app

    async def _reject(self, scope: dict[str, Any], receive: Any, send: Any, code: str, message: str) -> None:
        details = {"limit_bytes": MAX_AUDIO_BYTES} if code == "payload_too_large" else {}
        response = JSONResponse(
            jsonable_encoder(_error_body(code, message, details)),
            status_code=413 if code == "payload_too_large" else 422,
        )
        await response(scope, receive, send)

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if not (
            scope.get("type") == "http"
            and scope.get("method") == "POST"
            and str(scope.get("path", "")).endswith("/audio")
        ):
            await self.app(scope, receive, send)
            return

        limit = MAX_AUDIO_BYTES + MAX_MULTIPART_OVERHEAD
        for raw_name, raw_value in scope.get("headers", []):
            if raw_name.lower() == b"content-length":
                try:
                    declared_length = int(raw_value.decode("ascii"))
                except (UnicodeDecodeError, ValueError):
                    await self._reject(
                        scope, receive, send, "invalid_request", "Content-Length must be an integer."
                    )
                    return
                if declared_length > limit:
                    await self._reject(
                        scope,
                        receive,
                        send,
                        "payload_too_large",
                        "Audio upload exceeds the 25 MiB limit.",
                    )
                    return

        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message.get("type") != "http.request":
                return
            body = message.get("body", b"")
            total += len(body)
            if total > limit:
                await self._reject(
                    scope,
                    receive,
                    send,
                    "payload_too_large",
                    "Audio upload exceeds the 25 MiB limit.",
                )
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break

        body = b"".join(chunks)
        replayed = False

        async def replay_receive() -> dict[str, Any]:
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": body, "more_body": False}
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)


def create_app(
    pipeline: Any,
    validator: Callable[[dict, dict | None], dict] | None = None,
    harness: Callable[[dict, dict | None, list[dict] | None], dict] | None = None,
    fault_runner: Callable[[dict, dict | None], dict] | None = None,
) -> FastAPI:
    """Expose review routes over the supplied pipeline and optional pure services.

    Production composition belongs in run.py; isolated tests inject local doubles.
    Validation and harness results are checked before being saved as immutable
    records. Missing optional services return 503 rather than synthetic results.
    This app is for same-origin loopback use, not an authenticated public server.
    """
    if pipeline is None:
        raise TypeError("create_app requires a pipeline implementation")

    app = FastAPI(title="reBot episode review", version="0.1.0")
    app.state.pipeline = pipeline
    app.state.validator = validator
    app.state.harness = harness
    app.state.fault_runner = fault_runner

    app.add_middleware(_AudioBodyLimitMiddleware)

    @app.middleware("http")
    async def loopback_write_guard(request: Request, call_next: Callable[[Request], Awaitable[Any]]):
        if request.method != "OPTIONS":
            try:
                _check_request_host(request)
                if request.method not in {"GET", "HEAD"}:
                    _check_write_origin(request)
            except ApiError as exc:
                return _json_response(exc.code, exc.message, exc.details, exc.status_code)

        return await call_next(request)

    @app.exception_handler(ApiError)
    async def api_error_handler(_request: Request, exc: ApiError):
        return _json_response(exc.code, exc.message, exc.details, exc.status_code)

    @app.exception_handler(ValueError)
    async def value_error_handler(_request: Request, exc: ValueError):
        domain = _domain_error(exc)
        if domain is not None:
            return _json_response(domain.code, domain.message, domain.details, domain.status_code)
        LOGGER.exception("Unexpected ValueError")
        return _json_response("internal_error", "Internal server error.", {}, 500)

    @app.exception_handler(RequestValidationError)
    async def request_validation_handler(_request: Request, exc: RequestValidationError):
        return _json_response(
            "invalid_request",
            "Request validation failed.",
            {"errors": exc.errors()},
            422,
        )

    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(_request: Request, exc: StarletteHTTPException):
        code = "not_found" if exc.status_code == 404 else "http_error"
        return _json_response(code, str(exc.detail), {}, exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected_error_handler(_request: Request, exc: Exception):
        LOGGER.exception("Unhandled exception", exc_info=exc)
        return _json_response("internal_error", "Internal server error.", {}, 500)

    @app.get("/api/episodes")
    def list_episodes():
        return pipeline.list_episodes()

    @app.get("/api/episodes/{episode_key}")
    def get_episode(episode_key: str):
        return pipeline.get_episode(episode_key)

    @app.get("/api/episodes/{episode_key}/records")
    def get_records(episode_key: str):
        return pipeline.get_records(episode_key)

    @app.put("/api/episodes/{episode_key}/records/{kind}/{record_id}")
    async def put_record(episode_key: str, kind: str, record_id: str, request: Request):
        if kind not in RECORD_KINDS:
            raise ApiError("invalid_record", f"Unsupported record kind '{kind}'.", {"kind": kind})
        if kind in IMMUTABLE_EVIDENCE_KINDS:
            raise ApiError(
                "invalid_record",
                "Validation reports and harness runs are immutable evidence; use their dedicated endpoints.",
                {"kind": kind},
            )
        if (
            not record_id
            or record_id in {".", ".."}
            or "/" in record_id
            or "\\" in record_id
            or "\x00" in record_id
        ):
            raise ApiError("invalid_record", "Record ID is invalid.", {"record_id": record_id})
        body = await _read_json_object(request)
        payload = _validate_record_payload(body.get("payload"), kind)
        expected_revision = _require_int(body.get("expected_revision"), "expected_revision", minimum=0)
        return pipeline.save_record(kind, record_id, episode_key, payload, expected_revision)

    @app.post("/api/episodes/{episode_key}/audio")
    async def post_audio(episode_key: str, file: UploadFile = File(...)):
        raw_content_type = file.content_type
        if not _content_type_is_header_safe(raw_content_type):
            raise ApiError(
                "unsupported_media",
                "Audio upload content type is not a valid, header-safe MIME type.",
                {"content_type": raw_content_type},
            )
        base_type = _base_mime(raw_content_type)
        if base_type not in ALLOWED_AUDIO_TYPES:
            raise ApiError(
                "unsupported_media",
                "Audio upload must be webm, ogg, mp4, or wav.",
                {"content_type": raw_content_type},
            )

        chunks: list[bytes] = []
        total = 0
        try:
            while True:
                chunk = await file.read(64 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_AUDIO_BYTES:
                    raise ApiError(
                        "payload_too_large",
                        "Audio upload exceeds the 25 MiB limit.",
                        {"limit_bytes": MAX_AUDIO_BYTES},
                    )
                chunks.append(chunk)
        finally:
            await file.close()

        content = b"".join(chunks)
        if not content:
            raise ApiError("invalid_record", "Audio upload is empty.", {})
        return pipeline.put_audio(episode_key, content, raw_content_type)

    @app.get("/api/media/{media_id}")
    def get_media(media_id: str):
        if not _media_id_is_safe(media_id):
            raise ApiError("unsafe_path", "Media ID is not a registered identifier.", {"media_id": media_id}, 403)
        resolved = pipeline.resolve_media(media_id)
        if not isinstance(resolved, dict):
            raise ApiError("not_found", "Media was not found.", {"media_id": media_id})
        path = resolved.get("path")
        if not path:
            raise ApiError("not_found", "Media was not found.", {"media_id": media_id})
        path = Path(path)
        if not path.is_file():
            raise ApiError("not_found", "Media was not found.", {"media_id": media_id})
        return _RangeCorrectedFileResponse(
            path,
            media_type=_safe_media_type(resolved.get("content_type")),
            headers={"X-Content-Type-Options": "nosniff"},
        )

    @app.post("/api/episodes/{episode_key}/validate")
    async def validate(episode_key: str, request: Request):
        if validator is None:
            raise ApiError(
                "unavailable",
                "Validation is unavailable because no checker was composed.",
                {"feature": "validation"},
                503,
            )
        body = await _read_json_object(request)
        config = body.get("config")
        if config is not None and not isinstance(config, dict):
            raise ApiError("invalid_request", "'config' must be an object or null.", {"field": "config"})
        bundle = pipeline.get_episode(episode_key)
        report = validator(bundle, config)
        if not isinstance(report, dict):
            raise ApiError("invalid_record", "Validation checker returned a non-object report.", {})
        run_id = _validate_validation_report(report, episode_key)
        pipeline.save_record("validation_report", run_id, episode_key, report, 0)
        return report

    @app.post("/api/episodes/{episode_key}/fault-tests")
    async def run_fault_tests(episode_key: str, request: Request):
        if fault_runner is None:
            raise ApiError(
                "unavailable",
                "Controlled fault tests are unavailable because no fault runner was composed.",
                {"feature": "fault_tests"},
                503,
            )
        body = await _read_json_object(request)
        config = body.get("config")
        if config is not None and not isinstance(config, dict):
            raise ApiError("invalid_request", "'config' must be an object or null.", {"field": "config"})
        bundle = pipeline.get_episode(episode_key)
        result = fault_runner(copy.deepcopy(bundle), copy.deepcopy(config))
        if not isinstance(result, dict):
            raise ApiError("invalid_record", "Fault runner returned a non-object result.", {})
        _validate_fault_suite(result, episode_key)
        return result

    @app.get("/api/exports/{export_id}")
    def reopen_export(export_id: str):
        if not _export_id_is_safe(export_id):
            raise ApiError(
                "invalid_record",
                "export_id must be a URL-safe identifier.",
                {"export_id": export_id},
            )
        result = pipeline.reopen_export(export_id)
        if not isinstance(result, dict):
            raise ApiError("invalid_record", "Reopened export must be an object.", {})
        manifest = result.get("manifest")
        records = result.get("records")
        assets = result.get("assets")
        if not isinstance(manifest, dict) or not isinstance(records, list) or not isinstance(assets, list):
            raise ApiError(
                "invalid_record",
                "Reopened export must contain manifest, records, and assets.",
                {},
            )
        manifest_schema = manifest.get("schema_version")
        if not isinstance(manifest_schema, str) or not manifest_schema:
            raise ApiError("invalid_record", "Reopened manifest is missing schema_version.", {})
        if manifest.get("export_id") != export_id:
            raise ApiError(
                "invalid_record",
                "Reopened manifest export_id does not match the request.",
                {"export_id": manifest.get("export_id")},
            )
        for index, record in enumerate(records):
            if (
                not isinstance(record, dict)
                or not isinstance(record.get("kind"), str)
                or not isinstance(record.get("record_id"), str)
                or isinstance(record.get("revision"), bool)
                or not isinstance(record.get("revision"), int)
            ):
                raise ApiError(
                    "invalid_record",
                    "Reopened records must contain kind, record_id, and integer revision.",
                    {"record_index": index},
                )
        for index, asset in enumerate(assets):
            if not isinstance(asset, dict) or not isinstance(asset.get("media_id"), str):
                raise ApiError(
                    "invalid_record",
                    "Reopened assets must contain a media_id.",
                    {"asset_index": index},
                )
        _assure_json_finite(result, "Reopened export")
        return _scrub_export(result)

    @app.post("/api/episodes/{episode_key}/export-preview")
    async def export_preview(episode_key: str, request: Request):
        body = await _read_json_object(request)
        purpose = _require_str(body.get("purpose"), "purpose")
        return _scrub_export(pipeline.preview_export(episode_key, purpose))

    @app.post("/api/episodes/{episode_key}/exports")
    async def export_episode(episode_key: str, request: Request):
        body = await _read_json_object(request)
        purpose = _require_str(body.get("purpose"), "purpose")
        return _scrub_export(pipeline.export_episode(episode_key, purpose))

    @app.post("/api/episodes/{episode_key}/harness")
    async def run_harness(episode_key: str, request: Request):
        if harness is None:
            raise ApiError(
                "unavailable",
                "Mock harness is unavailable because no harness was composed.",
                {"feature": "harness"},
                503,
            )
        payload = await _read_json_object(request)
        bundle = pipeline.get_episode(episode_key)
        annotations = pipeline.get_records(episode_key)
        run = harness(payload, bundle, annotations)
        if not isinstance(run, dict):
            raise ApiError("invalid_record", "Harness returned a non-object run.", {})
        run_id = _validate_harness_run(run, episode_key, payload)
        pipeline.save_record("harness_run", run_id, episode_key, run, 0)
        return run

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    return app
