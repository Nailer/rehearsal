import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx

from rehearsal.recorder import Recorder
from rehearsal.stub import StubModel, pick_only


def _select_body() -> dict:
    return {"model": "m", "messages": [
        {"role": "system", "content": "You are an internal skill selection helper."},
        {"role": "user", "content": 'Available skills: - id=plan-checkpoints | name=P\nUser message: "plan it"\nRules: 1.'}]}


def test_stub_live_and_replay_round_trip(tmp_path) -> None:
    upstream = Recorder(responder=StubModel(pick_only("plan-checkpoints")))
    up_url = upstream.start()
    live = Recorder(upstream_base_url=up_url, api_key="secret-key")
    url = live.start()
    try:
        live.lane = "case:a"
        r = httpx.post(f"{url}/chat/completions", json=_select_body(), timeout=10)
        assert r.status_code == 200
        assert '"plan-checkpoints"' in r.json()["choices"][0]["message"]["content"]
        live.lane = "case:b"
        s = httpx.post(f"{url}/chat/completions", json={**_select_body(), "stream": True}, timeout=10)
        assert s.headers["content-type"].startswith("text/event-stream") and "data: [DONE]" in s.text
    finally:
        live.stop()
        upstream.stop()

    path = tmp_path / "rec.jsonl"
    live.save(path, meta={"provider": "test"})
    assert "secret-key" not in path.read_text()  # the real key never lands in a recording
    meta, exchanges = Recorder.load(path)
    assert meta["provider"] == "test" and [e["lane"] for e in exchanges] == ["case:a", "case:b"]

    replay = Recorder(replay=exchanges)
    rurl = replay.start()
    try:
        replay.lane = "case:a"
        again = httpx.post(f"{rurl}/chat/completions", json=_select_body(), timeout=10)
        assert again.json() == exchanges[0]["response"]
        replay.lane = "case:missing"
        assert httpx.post(f"{rurl}/chat/completions", json=_select_body(), timeout=10).status_code == 409
    finally:
        replay.stop()
    assert replay.unused_replay() == {"case:b": 1}


class _AlwaysThrottled(BaseHTTPRequestHandler):
    def do_POST(self) -> None:
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.dumps({"error": {"message": "We're experiencing high traffic right now"}}).encode()
        self.send_response(429)
        self.send_header("Retry-After", "1")
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args) -> None:
        pass


def test_recorder_hands_back_a_rate_limit_within_its_time_budget() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _AlwaysThrottled)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    rec = Recorder(upstream_base_url=f"http://127.0.0.1:{server.server_address[1]}/v1", api_key="k", budget_seconds=2.5)
    try:
        started = time.monotonic()
        status, payload, attempts, _ = rec.send({"model": "m", "messages": [{"role": "user", "content": "hi"}]})
        took = time.monotonic() - started
    finally:
        rec.stop()
        server.shutdown()
        server.server_close()
    assert status == 429 and "high traffic" in payload["error"]["message"]
    assert 2 <= attempts <= 3 and took < 4   # stopped retrying inside the budget instead of 8 attempts
