"""Exercise the installed LangChain + Google SDK offline, below the request hooks."""
import json
import socket

import httpx
import httpx2
import pytest

from deckgen import gemini


@pytest.mark.parametrize("name", ["gemini-3.8-flash", "gemini-3.5-flash-lite"])
def test_selected_pilot_endpoint(name, offline, monkeypatch):
    config, run = offline
    config["GEMINI_MODEL"] = name
    monkeypatch.setattr(gemini, "MODEL", gemini._selected_model())
    assert gemini.MODEL == name
    result = run()
    assert result["requests"] == 1 and result["events"][0]["modelVersion"] == name


@pytest.mark.parametrize("name", [None, "", "unapproved"])
def test_unconfigured_model_is_blocked(name, offline, monkeypatch):
    config, run = offline
    config["GEMINI_MODEL"] = name
    monkeypatch.setattr(gemini, "MODEL", gemini._selected_model())
    assert gemini.MODEL == "unconfigured"
    assert run()["status"] == "unverified_model"


@pytest.fixture
def offline(monkeypatch, tmp_path):
    monkeypatch.setattr(gemini, "MODEL", "gemini-3.8-flash")
    config = {"GOOGLE_API_KEY": "dummy-test-only", "GEMINI_MODEL": gemini.MODEL}
    monkeypatch.setattr(gemini, "dotenv_values", lambda *a, **kw: config)
    monkeypatch.setattr(socket.socket, "connect", lambda *a: pytest.fail("Network disabled"))
    calls = []

    def run(status=200, text="{}", **options):
        def send(client, request):
            assert request.url.path == f"/v1beta/models/{gemini.MODEL}:generateContent"
            calls.append(request.url.path)
            lib = httpx if isinstance(request, httpx.Request) else httpx2
            if status == "timeout":
                raise lib.ReadTimeout("dummy-test-only", request=request)
            body = {"error": {"message": "dummy-test-only", "code": status}}
            if status == 200:
                body = {"candidates": [{"content": {"role": "model", "parts": [{"text": text}]},
                                        "finishReason": "STOP"}],
                        "usageMetadata": {"totalTokenCount": 73}, "modelVersion": gemini.MODEL}
            return lib.Response(status, request=request, json=body)

        for lib in (httpx, httpx2):
            monkeypatch.setattr(lib.Client, "_send_single_request", send)
        result = gemini.pilot(root=tmp_path, **(options or {
            "free_tier_verified": True, "billing_disabled": True}))
        folder = tmp_path / result["evidence"]
        assert json.loads((folder / "summary.json").read_bytes()) == result
        assert all(b"dummy-test-only" not in f.read_bytes() for f in folder.iterdir())
        assert result["requests"] == len(calls) <= 1 and not result["retries"]
        return result

    return config, run


@pytest.mark.parametrize("status,expected", [
    (403, "access_denied"), (429, "quota_or_rate_limit"), (503, "provider_error"),
    ("timeout", "timeout"), (200, "invalid_response")])
def test_provider_failure(offline, status, expected):
    result = offline[1](status)
    assert result["status"] == expected and result["requests"] == 1
    display = gemini.pilot_report(result)
    assert "Retries: 0" in display and "summary.json" in display
    assert ("timed out" if status == "timeout" else f"HTTP {status}") in display
    assert result["schema_validation"] == ("failed" if status == 200 else "not run")
    if isinstance(status, int) and status != 200:
        assert result["events"][0]["error"] == {"code": status, "message": "[redacted]"}
        assert not result["retries"], "The one-request pilot never retries"


def test_preflight(offline):
    config, run = offline
    assert run(billing_disabled=False)["status"] == "billing_or_quota_unverified"
    config.pop("GOOGLE_API_KEY")
    assert run()["status"] == "missing_credentials"
    config.update(GOOGLE_API_KEY="dummy", GEMINI_MODEL="other")
    assert run()["status"] == "unverified_model"


def test_preview(offline, tmp_path):
    slides = [dict(id=f"s{i}", title="בדיקה", content=["דרישות CS201 הן CS101, MA101"],
                   notes="הסבר", source_ids=["lab1"], type="explanation", topic="architecture")
              for i in (1, 2)]
    result = offline[1](text=json.dumps({"slides": slides}))
    assert result["status"] == "passed" and result["slides"] == 2
    assert result["events"][0]["usage"]["totalTokenCount"] == 73
    display = gemini.pilot_report(result, tmp_path)
    assert "Schema validation: passed" in display
    assert display.count("Speaker notes") == 2
    assert all(slides[0][field] in display for field in ("title", "notes"))
    assert "CS201" in display and "Slide 2" in display


def test_hard_cap():
    with pytest.raises(ValueError):
        gemini.Meter(11)
    meter = gemini.Meter(10)
    before = meter.hooks()["request"][0]
    for _ in range(10):
        before(httpx.Request("POST", f"https://{gemini.HOST}/v1beta/models/{gemini.MODEL}:generateContent"))
    with pytest.raises(gemini.RequestBlocked):
        before(httpx.Request("POST", "https://example.invalid"))
    assert len(meter.events) == 10 and meter.stop == "request_limit"


def test_prompt_uses_catalog_and_hebrew_example():
    brief, _, catalog = gemini.load_inputs()
    expected = catalog.lookup(brief.course_id)
    prompt = gemini.pilot_prompt(brief, expected)
    assert "Every bullet point" in prompt and "Hebrew character" in prompt
    assert "English technical terms" in prompt and "JSON schema" in prompt
    assert all(course in prompt for course in [brief.course_id, *expected])
    assert f"קורס קדם נדרש: {expected[0]}" in prompt


def test_rejected_bullets_and_legacy_replay(offline, tmp_path):
    slides = [dict(id=f"s{i}", title="כותרת", content=["דרישות קדם של CS201"],
                   notes="הערת מרצה", source_ids=["lab1"], type="explanation",
                   topic="architecture") for i in (1, 2)]
    slides[1]["content"].extend(["CS101", "MA101"])
    raw = json.dumps({"slides": slides}, ensure_ascii=False)
    result = offline[1](text=raw)
    assert result["status"] == "invalid_response"
    assert [e["loc"] for e in result["validation_errors"]] == [
        ["slides", 1, "content", 1], ["slides", 1, "content", 2]]
    folder = tmp_path / result["evidence"]
    before = (folder / "summary.json").read_bytes()
    display = gemini.pilot_report(result, tmp_path)
    for part in ["API communication: success | HTTP 200", "Schema validation: failed",
                 "Content validation: rejected", "Slide 2, bullet 2", "Slide 2, bullet 3",
                 "slides[1].content[1]", "string_pattern_mismatch", "String should match pattern",
                 "Hebrew character", "CS101", "MA101", "הערת מרצה", "Total tokens: 73",
                 result["response_path"], result["evidence"] + "/summary.json"]:
        assert part in display
    del result["validation_errors"]
    assert gemini.pilot_report(result, tmp_path) == display
    assert (folder / "summary.json").read_bytes() == before
    assert (folder / "response.txt").read_bytes() == raw.encode()


def test_malformed_json_is_still_visible(offline, tmp_path):
    result = offline[1](text='{"slides":[')
    display = gemini.pilot_report(result, tmp_path)
    assert "json_invalid" in display and '{"slides":[' in display
