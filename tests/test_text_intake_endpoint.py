import json
import threading
import time
import urllib.error
import urllib.request
from http.server import HTTPServer

import pytest

import app as app_module


class _Captured:
    def __init__(self):
        self.calls = []
        self.event = threading.Event()


@pytest.fixture
def server(monkeypatch, tmp_path):
    captured = _Captured()

    def fake_run_pipeline(payload, transcript, output_dir, **kwargs):
        captured.calls.append({"payload": payload, "transcript": transcript, "output_dir": output_dir})
        captured.event.set()
        return {}

    import orchestrator
    monkeypatch.setattr(orchestrator, "run_pipeline", fake_run_pipeline)
    monkeypatch.setattr(app_module, "OUTPUT_DIR", str(tmp_path))

    httpd = HTTPServer(("127.0.0.1", 0), app_module.WebhookHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}", captured
    httpd.shutdown()


def _post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read())


def test_health(server):
    base, _ = server
    with urllib.request.urlopen(base + "/", timeout=5) as resp:
        assert resp.status == 200
        assert json.loads(resp.read())["status"] == "healthy"


def test_v2_payload_accepted_and_pipeline_gets_verbatim_transcript(server, payload_v2):
    base, captured = server
    status, body = _post(base + "/text-intake", payload_v2)
    assert status == 202
    assert body["status"] == "accepted"
    assert body["schema_version"] == 2
    assert body["transcript_mode"] == "verbatim"

    assert captured.event.wait(5)
    call = captured.calls[0]
    assert call["payload"]["birthday"] == "1991-11-04"
    assert call["payload"]["birth_location"] == "San Antonio, Texas, USA"
    assert call["payload"]["goal"]["end_goal"].startswith("Replace my $68k")
    assert call["payload"]["cosmic"]["systems_requested"][0] == "numerology"
    assert "AGENT: Yo. Real talk" in call["transcript"]
    assert call["output_dir"].split("/")[-1].startswith("Rivera_")


def test_v1_payload_still_accepted(server, payload_v1):
    base, captured = server
    status, body = _post(base + "/text-intake/", payload_v1)
    assert status == 202
    assert body["schema_version"] == 1
    assert body["transcript_mode"] == "synthetic"
    assert captured.event.wait(5)
    assert "Business idea: Meal-prep service" in captured.calls[0]["transcript"]


def test_missing_email_is_400(server):
    base, captured = server
    status, body = _post(base + "/text-intake", {"schema_version": 2, "subject": {"first_name": "x"}})
    assert status == 400
    assert body["error"] == "Email is required"
    time.sleep(0.1)
    assert captured.calls == []


def test_invalid_json_is_400(server):
    base, _ = server
    req = urllib.request.Request(base + "/text-intake", data=b"{not json", headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as exc:
        urllib.request.urlopen(req, timeout=5)
    assert exc.value.code == 400


def test_unknown_route_is_404(server):
    base, _ = server
    status, _ = _post(base + "/nope", {})
    assert status == 404
