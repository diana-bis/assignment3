"""Drive the real Gemini adapter and Deep Agent against offline HTTP responses."""
import json
import socket
from datetime import datetime, timedelta, timezone

import httpx
import httpx2
import pytest

from deckgen import gemini, workflow
from deckgen.catalog import ROOT
from deckgen.presentation import LIVE_READS, PresentationRun
from deckgen.validate import inspect_deck
from support import current_rules


def call(name, **args):
    return {"functionCall": {"name": name, "args": args}}


READ = [call("read_file", file_path=p) for p in LIVE_READS]
PLAN = [call("write_todos", todos=[dict(content="Generate and validate", status="in_progress")])]
DONE = [call("write_todos", todos=[dict(content="Generate and validate", status="completed")])]
END = [{"text": "Finished."}]
RAW = (ROOT / "tests/fixtures/outline.json").read_text(encoding="utf-8")


def save(raw=RAW):
    return [call("save_outline", outline_json=raw)]


def build(i):
    return [call("build_deck", spec_path=f"{i}/outline.json", output_name="presentation.pptx")]


@pytest.fixture
def clock(monkeypatch):
    class Clock:
        now = 0.0

        def __init__(self):
            self.waits = []

        def sleep(self, seconds):
            self.waits.append(seconds)
            self.now += seconds

        def utc(self):
            start = datetime(2026, 1, 1, tzinfo=timezone.utc)
            return (start + timedelta(seconds=self.now)).isoformat(timespec="milliseconds")

    fake = Clock()
    monkeypatch.setattr(gemini, "monotonic", lambda: fake.now)
    monkeypatch.setattr(gemini, "sleep", fake.sleep)
    monkeypatch.setattr(gemini, "_utc_now", fake.utc)
    return fake


@pytest.fixture
def drive(tmp_path, monkeypatch, clock):
    monkeypatch.setattr(gemini, "MODEL", "gemini-3.8-flash")
    monkeypatch.setattr("deckgen.presentation.MODEL", gemini.MODEL)
    monkeypatch.setattr(socket.socket, "connect", lambda *a: pytest.fail("Unexpected network"))
    monkeypatch.setattr(gemini, "dotenv_values", lambda *a, **kw: {
        "GOOGLE_API_KEY": "offline-fixture-key", "GEMINI_MODEL": gemini.MODEL})

    def run(steps, budget=10, confirmed=True, retry_wait=gemini.RETRY_BACKOFF_SECONDS,
            sectioned=False):
        sent, sizes = [], []

        def send(client, request):
            clock.now += 2.5
            lib = httpx if isinstance(request, httpx.Request) else httpx2
            sent.append(json.loads(request.content))
            sizes.append(len(request.content))
            if len(sent) > len(steps):
                pytest.fail("Unexpected extra HTTP send")
            step = steps[len(sent)-1]
            if step == "timeout":
                raise lib.ReadTimeout("offline-fixture-key", request=request)
            if isinstance(step, tuple):
                return lib.Response(step[0], request=request, json=step[1])
            if isinstance(step, int):
                return lib.Response(step, request=request, json={
                    "error": {"message": "offline-fixture-key", "code": step}})
            return lib.Response(200, request=request, json={
                "candidates": [{"content": {"role": "model", "parts": step},
                                "finishReason": "STOP"}],
                "modelVersion": gemini.MODEL,
                "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5,
                                  "totalTokenCount": 15}})

        for lib in (httpx, httpx2):
            monkeypatch.setattr(lib.Client, "_send_single_request", send)
        job = PresentationRun(root=tmp_path, mode="gemini", budget=budget, sectioned=sectioned,
                              free_tier_verified=confirmed, billing_disabled=confirmed)
        summary = job.execute()
        assert summary == json.loads((job.reports / "summary.json").read_bytes())
        trace = (job.reports / "trace.jsonl").read_text(encoding="utf-8")
        assert [json.loads(line) for line in trace.splitlines()] == job.events
        assert summary["requests"] == len(sent) == len(steps), job.events
        retried = [e["retry"] for e in job.meter.events]
        assert summary["retries"] == sum(retried) <= 1 and summary["mode"] == "gemini"
        gaps = [0] + [retry_wait if r else 15 for r in retried[1:]]
        assert clock.waits == gaps[1:]
        for i, event in enumerate(job.meter.events):
            assert event["wait_seconds"] == gaps[i]
            assert event["request_bytes"] == sizes[i] > 0
            assert event["duration_seconds"] == 2.5
            assert datetime.fromisoformat(event["finished_at"]) - datetime.fromisoformat(
                event["started_at"]) == timedelta(seconds=2.5)
        assert "offline-fixture-key" not in trace + str(summary)
        return job, summary, sent
    return run


@pytest.mark.parametrize("tool_time,wait", [(0, 15), (4.5, 10.5), (15, 0), (22, 0)])
def test_live_request_spacing(clock, tool_time, wait):
    meter = gemini.Meter(2, trace=[])
    hooks = meter.hooks()
    url = f"https://{gemini.HOST}/v1beta/models/{gemini.MODEL}:generateContent"
    for _ in range(2):
        meter.allow_turn()
        request = httpx.Request("POST", url)
        hooks["request"][0](request)
        clock.now += 3
        hooks["response"][0](httpx.Response(200, request=request, json={}))
        clock.now += tool_time
    first, second = meter.events
    assert first["wait_seconds"] == 0 and second["wait_seconds"] == wait
    assert second["duration_seconds"] == 3
    assert datetime.fromisoformat(second["started_at"]) - datetime.fromisoformat(
        first["finished_at"]) == timedelta(seconds=max(15, tool_time))
    with pytest.raises(gemini.RequestBlocked, match="request_limit"):
        meter.allow_turn()
    assert clock.waits == ([wait] if wait else [])


def test_scripted_run_never_waits(clock, tmp_path):
    job = PresentationRun(root=tmp_path)
    assert job.execute()["status"] == "passed"
    assert job.meter is None and not clock.waits


def test_success(drive):
    job, result, sent = drive([READ, PLAN, save(), build(0), DONE, END])
    assert result["status"] == "passed", job.events
    assert result["usage"]["totalTokenCount"] == 90
    assert job.reads == set(LIVE_READS) and job.planned
    assert "schema_version" in json.dumps(sent[1]["contents"])
    assert any(e["event"] == "reopen" for e in job.events)
    assert inspect_deck(RAW.encode(), job.root / result["path"]).report()["passed"]


def test_catalog_error_and_malformed_json_repaired(drive):
    data = json.loads(RAW)
    next(s for s in data["slides"] if s["type"] == "code")["expected_output"] = []
    wrong = json.dumps(data)
    job, result, sent = drive([READ, PLAN, save("{"), save(wrong), save(), build(2), DONE, END])
    assert result["status"] == "passed" and result["corrections"] == 2
    assert "catalog mismatch" in json.dumps(sent[4]["contents"])
    for i, raw in enumerate(("{", wrong, RAW)):
        assert (job.outputs / str(i) / "outline.json").read_bytes() == raw.encode()
        checks = json.loads((job.reports / str(i) / "checks.json").read_bytes())
        assert checks == result["attempts"][i] and checks["passed"] == (i == 2)


def test_no_fourth_attempt(drive):
    job, result, _ = drive([READ, PLAN, save("{"), save("[]"), save("{}")])
    assert result["status"] == "exhausted" and result["corrections"] == 2
    assert result["remaining"] and not result["path"]
    assert len(list(job.reports.glob("*/checks.json"))) == 3


def test_real_outline_feedback_reaches_google_request(drive):
    folder = ROOT / "tests/fixtures/gemini/72a290fb95294119a156720be4f751f5"
    raw = (folder / "attempt-0.json").read_text(encoding="utf-8")
    _, result, sent = drive([READ, PLAN, save(raw), END])
    assert result["status"] == "unresolved"
    responses = [part["functionResponse"] for msg in sent[3]["contents"]
                 for part in msg["parts"] if "functionResponse" in part]
    reply = next(e["response"] for e in responses if e["name"] == "save_outline")
    payload = json.dumps(reply, ensure_ascii=False)
    for value in ("s08", "s11", "s14", "s22", "dependencies", "content[3]",
                  "invalid_value", "expected", "correction", "Hebrew", "source_ids"):
        assert value in payload


def test_budget(drive):
    job, result, _ = drive([[READ[0]]] * 10)
    assert result["status"] == "request_limit" and not result["path"]
    assert len(job.meter.events) == 10


@pytest.mark.parametrize("error,reason", [(429, "quota_or_rate_limit"), (500, "provider_error"),
                                          ("timeout", "timeout"), (403, "access_denied")])
def test_provider_stop_with_prior_evidence(drive, error, reason):
    """Only 503 is retried: quota, other server errors and timeouts stop at once."""
    job, result, _ = drive([READ, PLAN, save("{"), error])
    assert result["status"] == reason and result["failed"] == 1 and result["retries"] == 0
    assert result["successful"] == 3 and result["usage"]["promptTokenCount"] == 30
    assert not result["path"] and (job.reports / "0/checks.json").exists()
    assert (job.outputs / "0/outline.json").read_bytes() == b"{"


GOOGLE_KEY = "AIza" + "Q" * 35


def unavailable(retry_delay=None, message="The model is overloaded. Please try again later."):
    details = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": "MODEL_OVERLOADED",
                "domain": "googleapis.com", "metadata": {"key": GOOGLE_KEY}}]
    if retry_delay:
        details.append({"@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": retry_delay})
    return (503, {"error": {"code": 503, "status": "UNAVAILABLE", "details": details,
                            "message": f"{message} key={GOOGLE_KEY} offline-fixture-key"}})


def test_unavailable_error_details_are_saved_without_secrets(drive):
    job, result, _ = drive([READ, PLAN, unavailable(), unavailable()])
    assert result["status"] == "provider_error" and result["retries"] == 1
    first, second = job.meter.events[2:]
    assert first["error"] == second["error"] == {
        "code": 503, "status": "UNAVAILABLE", "reasons": ["MODEL_OVERLOADED"],
        "message": "The model is overloaded. Please try again later. key=[redacted] [redacted]"}
    trace = (job.reports / "trace.jsonl").read_text(encoding="utf-8")
    assert GOOGLE_KEY not in trace and "metadata" not in trace


def test_single_unavailable_retry_recovers(drive):
    job, result, sent = drive([READ, PLAN, unavailable(), save(), build(0), DONE, END])
    assert result["status"] == "passed" and result["retries"] == 1
    assert result["successful"] == 6 and result["failed"] == 1 and result["requests"] == 7
    assert [e["retry"] for e in job.meter.events] == [False] * 3 + [True] + [False] * 3
    assert job.meter.events[3]["wait_seconds"] == gemini.RETRY_BACKOFF_SECONDS
    assert sent[3] == sent[2], "The retry must resend the identical request"


def test_retry_used_once_per_run(drive):
    job, result, _ = drive([READ, PLAN, unavailable(), save("{"), unavailable()])
    assert result["status"] == "provider_error" and result["retries"] == 1
    assert result["corrections"] == 0 and result["failed"] == 2


@pytest.mark.parametrize("delay,wait", [("60s", 60), ("10s", 45), ("1.5s", 45), ("90.25s", 90.25)])
def test_retry_honours_provider_delay(drive, delay, wait):
    job, result, _ = drive([READ, PLAN, unavailable(delay), save(), build(0), DONE, END],
                           retry_wait=wait)
    assert result["status"] == "passed"
    assert job.meter.events[2]["error"]["retry_delay_seconds"] == float(delay[:-1])


def test_no_retry_when_provider_delay_too_long(drive):
    job, result, _ = drive([READ, PLAN, unavailable("600s")])
    assert result["status"] == "provider_error" and result["retries"] == 0


def test_retry_counts_toward_budget(drive):
    job, result, _ = drive([READ, PLAN, unavailable()], budget=3)
    assert result["status"] == "provider_error" and result["retries"] == 0
    assert len(job.meter.events) == 3


def test_request_metadata_and_output_cap(drive):
    job, _, sent = drive([READ, PLAN, save(), build(0), DONE, END])
    assert all(m["generationConfig"]["maxOutputTokens"] == gemini.MAX_OUTPUT_TOKENS == 16384
               for m in sent)
    assert all(e["max_output_tokens"] == 16384 for e in job.meter.events)


def test_build_failures_stop(drive, monkeypatch):
    def fail(*a, **kw):
        raise OSError("offline-fixture-key")

    monkeypatch.setattr(workflow, "build_deck", fail)
    job, result, _ = drive([READ, PLAN, save(), build(0), save(), build(1), save(), build(2)])
    assert result["status"] == "exhausted" and not result["path"]
    assert all(a["errors"][0]["rule"] == "build" for a in result["attempts"])
    assert len(list(job.reports.glob("*/checks.json"))) == 3


def test_skill_example_mismatch(drive):
    data = json.loads(RAW)
    next(s for s in data["slides"] if s["type"] == "code")["code"] = "pass"
    job, result, _ = drive([READ, PLAN, save(json.dumps(data)), END])
    assert result["status"] == "unresolved" and result["remaining"][0]["rule"] == "skill_code"
    assert not list(job.outputs.rglob("*.pptx"))


def test_no_tool_receipts(drive):
    _, result, _ = drive([END])
    assert result["status"] == "rejected" and not result["path"]


def test_unconfirmed(drive):
    _, result, _ = drive([], confirmed=False)
    assert result["status"] == "billing_or_quota_unverified"


def test_retry_blocked_at_transport():
    meter = gemini.Meter(10, trace=[])
    send = meter.hooks()["request"][0]
    endpoint = f"https://{gemini.HOST}/v1beta/models/{gemini.MODEL}:generateContent"
    meter.allow_turn()
    send(httpx.Request("POST", endpoint))
    with pytest.raises(gemini.RequestBlocked, match="retry_blocked"):
        send(httpx.Request("POST", endpoint))
    assert len(meter.events) == 1


def section_calls(attempt=2, *, valid=False):
    """Replay the three real sections. Only the model fixture supplies corrections."""
    folder = ROOT / "tests/fixtures/gemini/72a290fb95294119a156720be4f751f5"
    slides = current_rules(json.loads((folder / f"attempt-{attempt}.json").read_bytes()))["slides"]
    if valid:
        # The reviewed standalone examples have documentation keys in these fields.
        from deckgen.schema import load_inputs
        documents = set(load_inputs()[0].allowed_source_ids)
        for i in (7, 10, 13):
            slide = slides[i]
            assert set(slide["dependencies"]) <= documents
            slide["dependencies"] = [d for d in slide["dependencies"] if d not in documents]
    return [[call("submit_section", section=k, slides_json=json.dumps(part, ensure_ascii=False))]
            for k, part in zip("ABC", [slides[:6], slides[6:15], slides[15:]], strict=True)]


def patch_deps(*ids):
    return [call("repair_sections", changes_json=json.dumps({"patches": [
        {"slide_id": sid, "field": "dependencies", "value": []} for sid in ids]}))]


def test_section_success_seven_real_http_sends_to_mock(drive):
    parts = section_calls(valid=True)
    job, result, sent = drive([READ, PLAN, *parts, build(0), DONE], sectioned=True)
    assert result["status"] == "passed", job.events[-3:]
    assert result["requests"] == len(sent) == 7 and result["corrections"] == 0
    assert len(result["sections"]) == 3 and result["usage"]["totalTokenCount"] == 105
    assert job.reads == set(LIVE_READS)
    assert all("direct_prerequisites" in json.dumps(req) for req in sent)
    # A's full tool exchange is gone before C. B carries the cross-section context.
    prior = [part["functionCall"]["args"]["section"] for msg in sent[4]["contents"]
             for part in msg["parts"] if part.get("functionCall", {}).get("name") == "submit_section"]
    assert prior == ["B"]
    assert [e["name"] for e in job.events if e["event"] == "tool"][-5:] == [
        "submit_section", "submit_section", "submit_section", "build_deck", "write_todos"]


def test_two_repairs_and_retry_fit_ten_sends(drive):
    a, b, c = section_calls()
    job, result, sent = drive([READ, PLAN, a, unavailable(), b, c,
                               patch_deps("s08"), patch_deps("s11", "s14"),
                               build(0), DONE], sectioned=True)
    assert result["status"] == "passed", job.events[-3:]
    assert result["requests"] == len(sent) == 10
    assert result["retries"] == 1 and result["corrections"] == 2
    assert sent[3] == sent[4]
    assert [result["sections"][k]["version"] for k in "ABC"] == [0, 2, 0]
    assert inspect_deck((job.outputs / "0/outline.json").read_bytes(),
                        job.root / result["path"]).report()["passed"]


def test_section_budget_blocks_eleventh_send(drive):
    a, b, c = section_calls()
    # Splitting the reads consumes an extra turn. Completion would need send 11.
    job, result, _ = drive([READ[:2], READ[2:], PLAN, a, unavailable(), b, c,
                            patch_deps("s08"), patch_deps("s11", "s14"), build(0)],
                           sectioned=True)
    assert result["status"] == "request_limit" and result["requests"] == 10
    assert result["retries"] == 1 and result["corrections"] == 2
    assert not result["path"] and (job.reports / "0/checks.json").exists()


def test_global_limit_and_frozen_versions(drive):
    job, result, _ = drive([READ, PLAN, *section_calls(), patch_deps("s08"), patch_deps("s11")],
                           sectioned=True)
    assert result["status"] == "exhausted" and result["corrections"] == 2
    assert all(e["slide"] == "s14" for e in result["remaining"])
    assert len(list((job.outputs / "sections/B").glob("*.json"))) == 3
    assert not result["path"]


@pytest.mark.parametrize("error,status", [(429, "quota_or_rate_limit"), ("timeout", "timeout"),
                                          (503, "provider_error")])
def test_partial_section_evidence_survives(drive, error, status):
    fail = [error, error] if error == 503 else [error]
    job, result, _ = drive([READ, PLAN, section_calls()[0], *fail], sectioned=True)
    assert result["status"] == status and not result["path"]
    assert list(result["sections"]) == ["A"]
    assert (job.outputs / "sections/A/0.json").exists()
    assert (job.reports / "sections/A/0.json").exists()


def test_section_repair_after_failed_build(drive, monkeypatch):
    original = workflow.build_deck
    def fail_once(*args, **kwargs):
        monkeypatch.setattr(workflow, "build_deck", original)
        raise OSError("local build failed")
    monkeypatch.setattr(workflow, "build_deck", fail_once)
    job, result, _ = drive([READ, PLAN, *section_calls(valid=True), build(0),
                            [call("repair_sections", changes_json="{}")], DONE], sectioned=True)
    assert result["status"] == "passed" and result["corrections"] == 1
    assert [a["passed"] for a in result["attempts"]] == [False, True]
    assert [e["rebuild"] for e in job.events if e["event"] == "build_deck"] == [False, True]


def test_structural_replacement_and_field_repairs_in_one_round(drive):
    a, b, c = section_calls(0)
    corrected = section_calls(valid=True)
    replacement = json.loads(corrected[1][0]["functionCall"]["args"]["slides_json"])
    references = json.loads(corrected[2][0]["functionCall"]["args"]["slides_json"])[-1]
    change = dict(replacements={"B": replacement}, patches=[
        dict(slide_id="s22", field="content", value=references["content"])])
    broken = [call("submit_section", section="B", slides_json="{")]
    job, result, _ = drive([READ, PLAN, a, broken, c,
                            [call("repair_sections", changes_json=json.dumps(change))],
                            build(0), DONE], sectioned=True)
    assert result["status"] == "passed" and result["corrections"] == 1
    assert (job.outputs / "sections/B/0.json").read_bytes() == b"{"


def test_resent_section_is_redirected_without_ending_the_run(drive):
    """Gemini run 9ae5ae20 resent a section to fix its errors before finishing C."""
    a, b, c = section_calls(valid=True)
    changed = json.loads(a[0]["functionCall"]["args"]["slides_json"])
    changed[0]["title"] = "כותרת אחרת"
    resent = [call("submit_section", section="A", slides_json=json.dumps(changed))]
    job, result, sent = drive([READ, PLAN, a, resent, b, c, resent, build(0), DONE],
                              sectioned=True)
    assert result["status"] == "passed", job.events[-3:]
    assert result["corrections"] == 0
    assert [e["section"] for e in job.events if e["event"] == "out_of_order"] == ["A", "A"]
    # The accepted version stays frozen, and each reply names the next step.
    saved = json.loads((job.outputs / "0/outline.json").read_bytes())
    assert saved["slides"][0]["title"] != "כותרת אחרת"
    assert "Submit section B now" in json.dumps(sent[4]["contents"])
    assert "Call build_deck" in json.dumps(sent[7]["contents"])


def test_section_errors_name_the_next_step(drive):
    a, b, c = section_calls()
    job, result, sent = drive([READ, PLAN, a, b, c, patch_deps("s08", "s11", "s14"),
                               build(0), DONE], sectioned=True)
    assert result["status"] == "passed"
    assert "Submit section C now" in json.dumps(sent[4]["contents"])
    assert "one repair_sections call" in json.dumps(sent[5]["contents"][-1])
