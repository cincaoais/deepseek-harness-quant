"""deck_server guards: /v2/ serves files inside ui_v2 only, and POSTs must be JSON from this app (CSRF)."""
import http.client
import json
import threading

import pytest

from deck.deck_server import BASE, Handler, Server


@pytest.fixture
def port():
    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server.server_address[1]
    server.shutdown()
    server.server_close()


def request(port, method, path, body=None, headers=None):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    conn.request(method, path, body=body, headers=headers or {})
    return conn.getresponse().status


def test_v2_stays_inside_ui_v2(port):
    assert request(port, "GET", "/v2/core/api.js") == 200
    from_root = "/" + BASE.relative_to(BASE.anchor).as_posix() + "/VERSION"   # "/v2//Desktop/..." on Windows
    for path in ["/v2/" + from_root, "/v2/" + (BASE / "VERSION").as_posix(), "/v2/../VERSION"]:
        assert request(port, "GET", path) == 404, path


def test_post_needs_json_from_this_app(port):
    body = json.dumps({"market": "XX", "code": "AAPL", "action": "buy"})   # unknown market: 400, nothing written
    json_type = {"Content-Type": "application/json"}
    assert request(port, "POST", "/api/markets/decide", body, {"Content-Type": "text/plain"}) == 403
    assert request(port, "POST", "/api/markets/decide", body, {**json_type, "Origin": "http://evil.example"}) == 403
    assert request(port, "POST", "/api/markets/decide", body, {**json_type, "Origin": f"http://127.0.0.1:{port}"}) == 400
    assert request(port, "POST", "/api/markets/decide", body, json_type) == 400
