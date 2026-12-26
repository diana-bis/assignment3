"""Explicit opt-in Gemini Developer API pilot. Importing this module is offline."""
import json
import re
from datetime import datetime, timezone
from threading import Lock
from time import monotonic, sleep
from uuid import uuid4

from dotenv import dotenv_values
from langsmith import tracing_context
from pydantic import Field, ValidationError

from .catalog import ROOT, Record
from .paths import development_dir
from .schema import General, load_inputs
from .workflow import MAX_REQUESTS

APPROVED_MODELS = frozenset({"gemini-3.5-flash-lite", "gemini-3.8-flash"})


def _selected_model():
    """Pin one model per kernel. Never echo an arbitrary .env value."""
    name = dotenv_values(ROOT / ".env", interpolate=False).get("GEMINI_MODEL")
    return name if name in APPROVED_MODELS else "unconfigured"


MODEL = _selected_model()
HOST = "generativelanguage.googleapis.com"
REQUEST_GAP_SECONDS = 15
# One paced retry, only for HTTP 503 (temporary capacity), counted in the request budget.
RETRY_BACKOFF_SECONDS = 45
MAX_RETRY_DELAY_SECONDS = 120
# A 22-slide outline needed about 8.7k output tokens; cap well above that.
MAX_OUTPUT_TOKENS = 16384
_GOOGLE_KEY = re.compile(r"AIza[0-9A-Za-z_-]{35}")
_CODE = re.compile(r"[A-Z][A-Z_]{0,63}")
_DELAY = re.compile(r"(\d{1,6}(?:\.\d{1,9})?)s")


def _utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class Preview(Record):
    """Use real slide contracts without relaxing the full outline's coverage rules."""
    slides: list[General] = Field(min_length=2, max_length=2)


def key_available():
    """Check the same local file used by the pilot, without returning credentials."""
    return bool((dotenv_values(ROOT / ".env", interpolate=False).get("GOOGLE_API_KEY") or "").strip())


def wire_schema():
    """Leave regex constraints to local Pydantic validation."""
    schema = Preview.model_json_schema()
    for field in schema["$defs"]["General"]["properties"].values():
        field.get("items", field).pop("pattern", None)
    return schema


def _error_details(response, secret):
    """Keep the provider's code, status, message and reasons; drop metadata and headers."""
    error = dict(code=response.status_code)
    try:
        body = response.json()["error"]
    except Exception:
        return error
    if not isinstance(body, dict):
        return error
    status = body.get("status")
    if isinstance(status, str) and _CODE.fullmatch(status):
        error["status"] = status
    message = body.get("message")
    if isinstance(message, str):
        if secret:
            message = message.replace(secret, "[redacted]")
        error["message"] = _GOOGLE_KEY.sub("[redacted]", message)[:500]
    reasons = []
    for detail in body.get("details") or []:
        if not isinstance(detail, dict):
            continue
        reason, delay = detail.get("reason"), detail.get("retryDelay")
        if isinstance(reason, str) and _CODE.fullmatch(reason):
            reasons.append(reason)
        if isinstance(delay, str) and _DELAY.fullmatch(delay):
            error["retry_delay_seconds"] = float(delay[:-1])
    if reasons:
        error["reasons"] = reasons
    return error


def _request_metadata(request):
    """Size and output cap only: the body itself carries course inputs, never logged."""
    meta = dict(request_bytes=len(request.content))
    try:
        cap = json.loads(request.content)["generationConfig"]["maxOutputTokens"]
    except Exception:
        return meta
    if type(cap) is int:
        meta["max_output_tokens"] = cap
    return meta


class RequestBlocked(RuntimeError):
    """No further provider traffic permitted."""


class Meter:
    """Synchronous HTTP hooks count provider attempts, including SDK retries."""

    def __init__(self, limit, *, trace=None):
        if type(limit) is not int or not 1 <= limit <= MAX_REQUESTS:
            raise ValueError(f"Expected 1-{MAX_REQUESTS} requests")
        self.limit = limit
        self.events = []
        self.trace = trace
        self.lock = Lock()
        self.stop = None
        self._finished = None
        self._started = None
        self._gap = REQUEST_GAP_SECONDS
        self._retry_next = False
        self.retries = 0
        self.secret = None  # Set by configured_model so error messages can be redacted.
        self.permitted = trace is None  # The standalone pilot has a single request.

    def _start(self):
        """Count local tool work toward the gap following the previous response."""
        now = monotonic()
        waited = 0.0
        gap, self._gap = self._gap, REQUEST_GAP_SECONDS
        if self._finished is not None:
            remaining = gap - (now - self._finished)
            if remaining > 0:
                sleep(remaining)
                waited = monotonic() - now
        self._started = monotonic()
        return dict(started_at=_utc_now(), wait_seconds=round(waited, 6))

    def _finish(self, event):
        self._finished = monotonic()
        event.update(finished_at=_utc_now(),
                     duration_seconds=round(self._finished - self._started, 6))

    def allow_turn(self):
        """Grant one HTTP send to the next synchronous agent model call."""
        with self.lock:
            if self.stop or len(self.events) >= self.limit:
                raise RequestBlocked(self.stop or "request_limit")
            self.permitted = True

    def retry_unavailable(self):
        """Permit one resend of the request that just got 503, if the budget allows."""
        with self.lock:
            last = self.events[-1] if self.events else {}
            delay = last.get("error", {}).get("retry_delay_seconds", 0)
            if (self.trace is None or self.retries or last.get("http_status") != 503
                    or len(self.events) >= self.limit or delay > MAX_RETRY_DELAY_SECONDS):
                return False
            self.retries += 1
            self.stop = None
            self.permitted = True
            self._gap = max(RETRY_BACKOFF_SECONDS, delay)
            self._retry_next = True
            return True

    def unanswered(self):
        """Failed requests, except a 503 that was answered by the permitted retry."""
        return [e for i, e in enumerate(self.events) if e["status"] != "success"
                and not (i + 1 < len(self.events) and self.events[i + 1]["retry"])]

    def hooks(self):
        # Functions keep the same meter when SDK options are deep-copied.
        def before(request):
            with self.lock:
                url = request.url
                if self.stop or len(self.events) >= self.limit:
                    self.stop = self.stop or "request_limit"
                    raise RequestBlocked(self.stop)
                if self.trace is not None and not self.permitted:
                    self.stop = "retry_blocked"
                    raise RequestBlocked(self.stop)
                self.permitted = False
                if (request.method != "POST" or url.scheme != "https" or url.host != HOST
                        or url.port not in (None, 443)
                        or url.path != f"/v1beta/models/{MODEL}:generateContent"):
                    self.stop = "unexpected_endpoint"
                    raise RequestBlocked(self.stop)
                event = dict(event="request", number=len(self.events)+1, status="pending",
                             retry=self._retry_next, **self._start(),
                             **_request_metadata(request))
                self._retry_next = False
                request.extensions["deck_event"] = event
                self.events.append(event)
                if self.trace is not None:
                    self.trace.append(event)

        def after(response):
            event = response.request.extensions["deck_event"]
            code = response.status_code
            event["http_status"] = code
            try:
                response.read()
            except Exception:
                event["status"] = "failed"
                raise
            finally:
                self._finish(event)
            event["status"] = "success" if code == 200 else "failed"
            if code != 200:
                event["error"] = _error_details(response, self.secret)
                self.stop = {429: "quota_or_rate_limit", 408: "timeout", 504: "timeout",
                             401: "credentials_rejected", 403: "access_denied"}.get(
                                 code, "provider_error")
                return
            data = response.json()
            for field in ("modelVersion", "responseId"):
                value = data.get(field)
                if isinstance(value, str) and re.fullmatch(r"[\w.:-]{1,160}", value):
                    event[field] = value
            event["usage"] = {k: v for k, v in (data.get("usageMetadata") or {}).items()
                              if k.endswith("TokenCount") and type(v) is int}

        return {"request": [before], "response": [after]}

    def failure(self, exc):
        if self.events and self.events[-1]["status"] == "pending":
            self.events[-1]["status"] = "failed"
            self._finish(self.events[-1])
        while exc is not None:
            if "timeout" in type(exc).__name__.lower():
                return "timeout"
            exc = exc.__cause__
        return self.stop or "provider_error"


def configured_model(meter, *, free_tier_verified=False, billing_disabled=False):
    """Both flags require fresh operator verification for the exact .env project."""
    if free_tier_verified is not True or billing_disabled is not True:
        raise RequestBlocked("billing_or_quota_unverified")
    config = dotenv_values(ROOT / ".env", interpolate=False)
    key = (config.get("GOOGLE_API_KEY") or "").strip()
    if not key:
        raise RequestBlocked("missing_credentials")
    if MODEL not in APPROVED_MODELS or config.get("GEMINI_MODEL") != MODEL:
        raise RequestBlocked("unverified_model")
    meter.secret = key
    from langchain_google_genai import ChatGoogleGenerativeAI

    return ChatGoogleGenerativeAI(
        model=MODEL, api_key=key, vertexai=False, use_interactions_api=False,
        base_url=f"https://{HOST}", timeout=60, max_retries=1, cache=False,
        max_output_tokens=MAX_OUTPUT_TOKENS,
        disable_streaming=True, client_args={"trust_env": False, "follow_redirects": False,
                                             "event_hooks": meter.hooks()})


def pilot_prompt(brief, expected):
    return (
        "Write exactly two concise educational slides in Hebrew for the University Course "
        "Assistant. Explain LangChain tool calls versus actual tool execution, then answer "
        f"{brief.question} Use the supplied catalog as the authority. The direct prerequisites "
        f"for {brief.course_id} are {expected}. Include the course and all its direct "
        "prerequisite IDs in the visible content. Do not invent courses. "
        "Every bullet point (each content array item) must contain at least one Hebrew "
        "character [א-ת]. English technical terms and course identifiers may appear alongside "
        "Hebrew text. Never use a bare course ID as a bullet. "
        f"Valid bullet example: קורס קדם נדרש: {expected[0]}. "
        "Write titles and speaker notes in Hebrew. Use unique ASCII ids s1 and s2, "
        'type explanation, topic architecture then summary, source_ids ["lab1"]. '
        "Strictly follow the supplied JSON schema. Return only JSON.")


def _errors(exc):
    """Store exact Pydantic locations, types and messages without duplicating inputs."""
    return [dict(loc=list(e["loc"]), type=e["type"], msg=e["msg"])
            for e in exc.errors(include_input=False)]


def pilot(*, free_tier_verified=False, billing_disabled=False, root=ROOT):
    """One request doubles as the connectivity and structured generation test."""
    meter = Meter(1)
    folder = development_dir(root, "reports", "gemini", uuid4().hex)
    result = dict(mode="gemini", model=MODEL, events=meter.events, schema_validation="not run",
                  evidence=folder.relative_to(root).as_posix())
    try:
        model = configured_model(meter, free_tier_verified=free_tier_verified,
                                 billing_disabled=billing_disabled)
        brief, _, catalog = load_inputs()
        expected = catalog.lookup(brief.course_id)
        prompt = pilot_prompt(brief, expected)
        with tracing_context(enabled=False):
            answer = model.invoke(prompt, response_mime_type="application/json",
                                  response_json_schema=wire_schema(),
                                  max_output_tokens=2048)
        if len(meter.events) != 1 or meter.events[0].get("http_status") != 200:
            raise RequestBlocked("unverified_transport")
        raw = answer.text
        (folder / "response.txt").write_bytes(raw.encode("utf-8"))
        result["response_path"] = f"{result['evidence']}/response.txt"
        if not meter.events[0].get("modelVersion", "").startswith(MODEL):
            raise RequestBlocked("unverified_model_version")
        result["schema_validation"] = "failed"
        try:
            preview = Preview.model_validate_json(raw)
        except ValidationError as exc:
            result["validation_errors"] = _errors(exc)
            raise
        result["schema_validation"] = "passed"
        visible = " ".join(t for s in preview.slides for t in s.content)
        issues = []
        if len({s.id for s in preview.slides}) != len(preview.slides):
            issues.append("Slide IDs must be unique.")
        for i, slide in enumerate(preview.slides, 1):
            if slide.source_ids != ["lab1"]:
                issues.append(f"Slide {i} must cite lab1.")
        if set(re.findall(r"\b[A-Z]{2,5}\d{3}\b", visible)) != {brief.course_id, *expected}:
            issues.append(f"Expected {brief.course_id} and direct prerequisites {expected}.")
        if issues:
            result["rejections"] = issues
            raise ValueError("Content checks failed")
        (folder / "preview.json").write_text(preview.model_dump_json(indent=2), encoding="utf-8")
        result.update(status="passed", slides=len(preview.slides))
    except RequestBlocked as exc:
        result["status"] = str(exc)
    except (ValidationError, ValueError):
        result["status"] = meter.stop or ("invalid_response" if meter.events else "configuration_error")
    except Exception as exc:
        # Never serialize provider exceptions, headers, URLs or credentials.
        result["status"] = meter.failure(exc)
    successful = sum(e["status"] == "success" for e in meter.events)
    result.update(requests=len(meter.events), retries=meter.retries, successful=successful,
                  failed=len(meter.events)-successful)
    (folder / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def _diagnostic(error):
    loc = error["loc"]
    path = "".join(f"[{k}]" if isinstance(k, int) else "." + k for k in loc).lstrip(".")
    label = ""
    if len(loc) >= 2 and loc[0] == "slides" and isinstance(loc[1], int):
        label = f"Slide {loc[1]+1}"
        if len(loc) >= 4 and loc[2] == "content" and isinstance(loc[3], int):
            label += f", bullet {loc[3]+1}"
        label += " | "
    reason = error["msg"]
    if error["type"] == "string_pattern_mismatch" and "[א-ת]" in reason:
        reason += " (at least one Hebrew character is required)"
    return f"{label}{path or 'response'} | {error['type']} | {reason}"


def _generated_lines(raw):
    """Display rejected slides without requiring them to pass validation first."""
    try:
        slides = json.loads(raw)["slides"]
        if not isinstance(slides, list) or not slides:
            return [raw]
        lines = []
        for number, slide in enumerate(slides, 1):
            lines.extend(["", f"Slide {number}", str(slide["title"])])
            if not isinstance(slide["content"], list):
                return [raw]
            lines.extend(f"{i}. {text}" for i, text in enumerate(slide["content"], 1))
            lines.extend(["Speaker notes", str(slide["notes"])])
        return lines
    except (ValueError, KeyError, TypeError):
        return [raw]


def pilot_report(result, root=ROOT):
    """Format saved evidence as plain text, never rendering model-supplied markup."""
    folder = root / result["evidence"]
    event = (result["events"] or [{}])[-1]
    usage = event.get("usage", {})
    code = event.get("http_status")
    status = result["status"]
    message = {
        503: "Service unavailable. Wait before trying again manually.",
        429: "Rate limit or quota exhausted. Check the project's free quota.",
        403: "Access denied. Check the selected project and model access.",
        401: "Authentication failed. Check the local API key.",
    }.get(code) or {
        "timeout": "Request timed out. The provider may have received it.",
        "invalid_response": "The response failed schema, source or course checks.",
        "missing_credentials": "Missing GOOGLE_API_KEY in .env.",
        "unverified_model": "The configured model does not match the approved model.",
        "billing_or_quota_unverified": "Free-tier eligibility or disabled billing was not confirmed.",
        "provider_error": "Provider or connection error. Check connectivity and service status.",
    }.get(status, "No validated sample was produced.")
    lines = [
        "Mode: Live Gemini pilot",
        f"Model: {event.get('modelVersion', result['model'])}",
        f"API communication: {event.get('status', 'not attempted')} | HTTP {code or 'unavailable'}",
        f"Execution status: {status}",
        f"Requests: {result['requests']} | Retries: {result['retries']}",
        f"Input tokens: {usage.get('promptTokenCount', 'unavailable')}",
        f"Output tokens: {usage.get('candidatesTokenCount', 'unavailable')}",
        f"Total tokens: {usage.get('totalTokenCount', 'unavailable')}",
        f"Schema validation: {result['schema_validation']}",
        f"Content validation: {'passed' if status == 'passed' else 'rejected' if status == 'invalid_response' else 'not run'}",
        f"Validation report: {result['evidence']}/summary.json",
    ]
    response = folder / "response.txt"
    errors = result.get("validation_errors", [])
    if response.is_file():
        lines.append(f"Saved response: {result['evidence']}/response.txt")
        raw = response.read_text(encoding="utf-8")
        # Older reports did not persist field errors. Replay locally without writing.
        if result["schema_validation"] == "failed" and not errors:
            try:
                Preview.model_validate_json(raw)
            except ValidationError as exc:
                errors = _errors(exc)
        lines.extend(_generated_lines(raw))
    if status != "passed":
        lines.extend(["", "Reason for rejection" if status == "invalid_response" else "Execution error"])
        lines.extend([_diagnostic(e) for e in errors] or result.get("rejections") or [message])
    return "\n".join(lines)
