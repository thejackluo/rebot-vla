"""Local FastAPI workbench for episode review.

The application is intentionally a thin HTTP projection of the frozen
``rebot.parallel/1`` boundary.  Every real data operation is delegated to the
injected pipeline; validation and harness execution are optional injected
services.  Tests use local fakes, while ``run.py`` composes the real siblings.
"""

from __future__ import annotations

import json
import logging
import os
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
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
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


async def _read_json_object(request: Request) -> dict[str, Any]:
    try:
        body = await request.json()
    except (json.JSONDecodeError, UnicodeDecodeError, ValueError):
        raise ApiError("invalid_request", "Request body must be valid JSON.", {})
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


def _scrub_export(result: Any) -> Any:
    if isinstance(result, dict) and "manifest_path" in result:
        result = dict(result)
        result["manifest_path"] = None
    return result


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
) -> FastAPI:
    """Create the local review application with injected boundaries."""
    if pipeline is None:
        raise TypeError("create_app requires a pipeline implementation")

    app = FastAPI(title="reBot episode review", version="0.1.0")
    app.state.pipeline = pipeline
    app.state.validator = validator
    app.state.harness = harness

    app.add_middleware(_AudioBodyLimitMiddleware)

    @app.middleware("http")
    async def loopback_write_guard(request: Request, call_next: Callable[[Request], Awaitable[Any]]):
        if request.method not in {"GET", "HEAD", "OPTIONS"}:
            try:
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
        base_type = _base_mime(file.content_type)
        if base_type not in ALLOWED_AUDIO_TYPES:
            raise ApiError(
                "unsupported_media",
                "Audio upload must be webm, ogg, mp4, or wav.",
                {"content_type": file.content_type},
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
        return pipeline.put_audio(episode_key, content, file.content_type or base_type)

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
        return FileResponse(
            path,
            media_type=resolved.get("content_type") or "application/octet-stream",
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
        run_id = report.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise ApiError("invalid_record", "Validation report is missing run_id.", {})
        pipeline.save_record("validation_report", run_id, episode_key, report, 0)
        return report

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
        run_id = run.get("run_id")
        if not isinstance(run_id, str) or not run_id:
            raise ApiError("invalid_record", "Harness run is missing run_id.", {})
        if run.get("mode") != "mock":
            raise ApiError("invalid_record", "Only mock harness runs are accepted.", {"mode": run.get("mode")})
        if run.get("execution_allowed") is not False:
            raise ApiError(
                "invalid_record",
                "Harness runs must report execution_allowed=false.",
                {"execution_allowed": run.get("execution_allowed")},
            )
        pipeline.save_record("harness_run", run_id, episode_key, run, 0)
        return run

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(STATIC_DIR / "index.html", media_type="text/html")

    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    return app
