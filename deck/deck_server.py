# -*- coding: utf-8 -*-
"""deck/deck_server.py — local web server for the US / Bursa Malaysia app (stdlib only).

Serves the ui_v2 pages and static files, the /api/markets* API (data/, strategy/, backtest/,
broker/), /api/harness and /api/build_mode, and proxies /api/proxy/* to DeepSeek HARNESS on :3080.
launcher.py imports Handler and PORT; run directly with: python deck/deck_server.py [--port 8787]
"""
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
PORT = 8787


class Server(ThreadingHTTPServer):
    # On Windows SO_REUSEADDR lets a second server bind a port that is already serving, and requests
    # then land on either one; without it a second start fails with "address in use" instead.
    allow_reuse_address = sys.platform != "win32"

# route → ui_v2/pages file; the .html variants keep old links working
PAGES = {
    "/": "portal.html",
    "/pitch": "pitch.html",
    "/holdings": "holdings.html",
    "/factors": "factors.html",
    "/backtest": "backtest.html",
    "/data": "data.html",
    "/control": "control.html",
}


def _json_safe(o):
    """★2026-08-13 #326：全局清洗 NaN/Infinity → None（序列化兜底）。
    factor_corr 矩阵含 NaN，Python json.dumps 默认输出非法字面量 `NaN`，
    前端浏览器 JSON.parse 抛 SyntaxError → 整个接口加载失败。
    所有 /api/live 响应统一走这里清洗，杜绝非法 JSON。"""
    import math
    if isinstance(o, float):
        return None if (math.isnan(o) or math.isinf(o)) else o
    if isinstance(o, dict):
        return {k: _json_safe(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_json_safe(v) for v in o]
    return o


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        sys.stderr.write(f"[deck] {self.address_string()} {fmt % args}\n")

    def _send(self, code: int, body: bytes, ctype: str = "application/json"):
        try:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError, TimeoutError):
            # ★2026-08-15 客户端中止容错：浏览器刷新/关页/无头工具超时等会 10053 中止连接，
            #   写响应抛异常——静默吞掉（单请求失败不影响服务；此前会在日志刷整页 traceback）
            pass

    def _send_json(self, obj, code: int = 200):
        try:
            obj = _json_safe(obj)
        except Exception:
            pass
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _redirect(self, location: str):
        """★U1-4 301 合并：旧页路由 → 新页（浏览器自动跳转，老链接/书签仍可用）"""
        self.send_response(301)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _v2_page(self, name: str, missing_txt: str):
        """★V8 路由切换（#292）：读 ui_v2/pages/{name}（API 驱动静态页——改文件即生效，无时间戳机制）"""
        f = BASE / "ui_v2" / "pages" / name
        return self._send(200, f.read_bytes() if f.exists() else missing_txt.encode("utf-8"), "text/html; charset=utf-8")

    def _market(self):
        """Market from ?market= (default US), for the US / MY routes."""
        import urllib.parse
        if str(BASE) not in sys.path:
            sys.path.insert(0, str(BASE))
        from data.markets import get_market
        query = urllib.parse.parse_qs(self.path.split("?", 1)[1] if "?" in self.path else "")
        return get_market((query.get("market") or ["US"])[0])

    def _read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0:
            return {}
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def do_GET(self):
        path = self.path.split("?")[0]
        page = PAGES.get(path[:-len(".html")] if path.endswith(".html") else path)
        if page:
            return self._v2_page(page, page + " missing")
        if path == "/api/harness":   # ★2026-08-15 harness 状态快照（output/harness_state.json，agent 维护）
            try:
                _hs = BASE / "output" / "harness_state.json"
                if _hs.exists():
                    return self._send_json(json.loads(_hs.read_text(encoding="utf-8")))
                # 未生成是正常状态（由 HARNESS agent 写入）：200 + error，页面显示「快照未就绪」而非读取失败
                return self._send_json({"harness": {"online": False}, "error": "harness_state.json 未生成"})
            except Exception as e:
                return self._send_json({"error": str(e)}, 500)
        if path == "/api/markets/desk":   # US / MY decision desk: cards, decisions, buy list, tracking
            try:
                market = self._market()
                from strategy.market_track import build_desk
                return self._send_json({"ok": True, **build_desk(market)})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/positions":   # US / MY holdings with marks and exit alerts
            try:
                market = self._market()
                from strategy.market_positions import build_book
                return self._send_json({"ok": True, **build_book(market)})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/personas":   # US / MY AI personas: system prompts and the live snapshot
            try:
                market = self._market()
                from strategy import market_personas as mpe
                return self._send_json({"ok": True, **mpe.build_persona_desk(market)})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/orders":   # US / MY order desk: drafts, risk checks, moomoo orders (reads files only)
            try:
                market = self._market()
                from strategy.market_orders import build_order_desk
                return self._send_json({"ok": True, **build_order_desk(market)})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/overview":   # one row per market for the portal and report pages
            try:
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from data.markets import list_markets
                from strategy.market_overview import build_overview
                return self._send_json({"ok": True, "results": [build_overview(m) for m in list_markets().values()]})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/timing":   # L0 overlay and calendar-window tests (backtest/market_timing.py)
            try:
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from backtest.market_timing import get_timing_report
                from data.markets import list_markets
                reports = [get_timing_report(mid) for mid in list_markets()]
                return self._send_json({"ok": True, "results": [r for r in reports if r]})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/validation":   # latest US / Bursa factor validation (backtest/market_validation.py)
            try:
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from backtest.market_validation import get_latest_report
                from data.markets import list_markets
                reports = [get_latest_report(mid) for mid in list_markets()]
                return self._send_json({"ok": True, "results": [r for r in reports if r]})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets":   # US / Bursa Malaysia data coverage (config/markets.yaml, data/market_update.py)
            try:
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from data.market_store import build_status
                from data.markets import list_markets
                return self._send_json({"ok": True, "results": [build_status(m) for m in list_markets().values()]})
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/build_mode":   # ★2026-08-16 构建模式（dev=开发版徽章 / release=公测发布版无徽章；config/ui_build.json 驱动）
            try:
                _bm = BASE / "config" / "ui_build.json"
                if _bm.exists():
                    _cfg = json.loads(_bm.read_text(encoding="utf-8"))
                    return self._send_json({
                        "mode": _cfg.get("mode", "release"),
                        "label": _cfg.get("label", "DEV 开发版"),
                        "hint": _cfg.get("hint", "内部测试构建，非公测发布版"),
                    })
                return self._send_json({"mode": "release"})
            except Exception as e:
                return self._send_json({"mode": "release", "error": str(e)})
        if path.startswith("/api/proxy/"):   # ★2026-08-16 反向代理 GET → :3080 HARNESS（前端同源访问，零跨源）
            import urllib.request as _ur
            import urllib.error as _ue
            _tgt = "http://127.0.0.1:3080/" + path[len("/api/proxy/"):]
            if "?" in self.path:
                _tgt += "?" + self.path.split("?", 1)[1]
            try:
                _r = _ur.urlopen(_ur.Request(_tgt), timeout=40)
                _data = _r.read()
                try:
                    return self._send_json(json.loads(_data.decode("utf-8")))
                except Exception:
                    self.send_response(_r.status)
                    self.send_header("Content-Type", _r.headers.get("Content-Type", "application/json"))
                    self.end_headers()
                    self.wfile.write(_data)
                    return
            except _ue.HTTPError as e:
                _d = e.read()
                try:
                    return self._send_json(json.loads(_d.decode("utf-8")), e.code)
                except Exception:
                    return self._send_json({"ok": False, "error": "proxy upstream " + str(e.code)}, e.code)
            except Exception as e:
                return self._send_json({"ok": False, "error": "proxy: " + str(e)}, 502)
        if path == "/v2" or path == "/v2/":   # ★#366 旧骨架页 → 301 门户（index.html 是"V2 建设中"历史残留，主入口已切 /）
            return self._redirect("/")
        if path.startswith("/v2/"):   # ★2026-08-13 UI v2 静态路由（ui_v2/ 目录——API 驱动静态页，无生成器机制）
            _root = (BASE / "ui_v2").resolve()
            f = (_root / path[len("/v2/"):]).resolve()
            if f.is_relative_to(_root) and f.is_file():   # "..", "/x" or "C:/x" must not leave ui_v2
                _ct = "text/css; charset=utf-8" if f.suffix == ".css" else (
                    "application/javascript; charset=utf-8" if f.suffix == ".js" else "text/html; charset=utf-8")
                return self._send(200, f.read_bytes(), _ct)
            return self._send(404, b"ui_v2 404", "text/plain; charset=utf-8")
        return self._send_json({"error": f"未知路由 {path}"}, 404)

    def do_POST(self):
        path = self.path.split("?")[0]
        # CSRF: another site can only POST forms / text/plain without a CORS preflight (never answered here),
        # and a DNS-rebound page sends its own Origin. Scripts send no Origin and pass.
        port = self.server.server_address[1]
        if (self.headers.get_content_type() != "application/json"
                or self.headers.get("Origin") not in (None, f"http://127.0.0.1:{port}", f"http://localhost:{port}")):
            return self._send_json({"ok": False, "error": "Forbidden", "message": "JSON POSTs from this app only"}, 403)
        if path.startswith("/api/proxy/"):   # ★2026-08-16 反向代理 POST → :3080（删除/批量/清空/发送全走这里）
            import urllib.request as _ur
            import urllib.error as _ue
            _tgt = "http://127.0.0.1:3080/" + path[len("/api/proxy/"):]
            try:
                _body = self._read_json()
                _req = _ur.Request(_tgt, data=json.dumps(_body).encode("utf-8"),
                                   headers={"Content-Type": "application/json"})
                _r = _ur.urlopen(_req, timeout=60)
                _data = _r.read()
                try:
                    return self._send_json(json.loads(_data.decode("utf-8")))
                except Exception:
                    self.send_response(_r.status)
                    self.send_header("Content-Type", _r.headers.get("Content-Type", "application/json"))
                    self.end_headers()
                    self.wfile.write(_data)
                    return
            except _ue.HTTPError as e:
                _d = e.read()
                try:
                    return self._send_json(json.loads(_d.decode("utf-8")), e.code)
                except Exception:
                    return self._send_json({"ok": False, "error": "proxy upstream " + str(e.code)}, e.code)
            except Exception as e:
                return self._send_json({"ok": False, "error": "proxy: " + str(e)}, 502)
        if path == "/api/markets/positions":   # US / MY fills: open / close / delete (strategy/market_positions.py)
            try:
                rec = self._read_json()
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from data.markets import get_market
                from strategy import market_positions as mp
                market, action = get_market(str(rec.get("market", ""))), rec.get("action")
                if action == "open":
                    result = mp.create_position(market, rec.get("code", ""), rec.get("shares", 0), rec.get("price", 0),
                                                rec.get("date"), rec.get("fees"), str(rec.get("note") or ""))
                elif action == "close":
                    result = mp.close_position(market, str(rec.get("id", "")), rec.get("price", 0), rec.get("date"),
                                               rec.get("fees"), str(rec.get("reason") or "manual"))
                elif action == "delete":
                    result = mp.delete_position(market, str(rec.get("id", "")))
                else:
                    raise ValueError("action must be open, close or delete")
                return self._send_json({"ok": True, "position": result})
            except (KeyError, TypeError, ValueError) as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 400)
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/persona_chat":   # ask a US / MY persona (empty text = daily review)
            try:
                rec = self._read_json()
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from data.markets import get_market
                from data.providers.base import ProviderError
                from strategy.market_personas import handle_consult
                try:
                    result = handle_consult(get_market(str(rec.get("market", ""))), str(rec.get("persona", "")),
                                            str(rec.get("text") or "").strip() or None)
                except ProviderError as e:
                    return self._send_json({"ok": False, "error": "ProviderError", "message": str(e)}, 502)
                return self._send_json({"ok": True, **result})
            except (KeyError, ValueError) as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 400)
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/persona_record":   # record a US / MY persona reply's JSON decisions
            try:
                rec = self._read_json()
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from data.markets import get_market
                from strategy.market_personas import update_persona_decisions
                result = update_persona_decisions(get_market(str(rec.get("market", ""))), str(rec.get("persona", "")),
                                                  str(rec.get("text") or ""))
                return self._send_json({"ok": True, **result})
            except (KeyError, ValueError) as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 400)
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/orders":   # US / MY orders: send (confirmed), cancel, sync, kill switch
            try:
                rec = self._read_json()
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from broker.moomoo_broker import BrokerError
                from data.markets import get_market
                from strategy import market_orders as mo
                action = rec.get("action")
                if action == "kill":
                    return self._send_json({"ok": True, **mo.update_kill_switch(bool(rec.get("is_on")))})
                market = get_market(str(rec.get("market", "")))
                if action == "send":
                    if rec.get("confirm") is not True:
                        raise ValueError("send needs confirm: true")
                    order = mo.handle_send(market, str(rec.get("key", "")), rec.get("qty"))
                    return self._send_json({"ok": order["status"] != "failed", "order": order,
                                            "message": order["message"] or f"order {order['broker_order_id']} sent"})
                if action == "cancel":
                    return self._send_json({"ok": True, "order": mo.handle_cancel(market, str(rec.get("id", "")))})
                if action == "sync":
                    return self._send_json({"ok": True, **mo.handle_sync(market)})
                raise ValueError("action must be send, cancel, sync or kill")
            except BrokerError as e:
                return self._send_json({"ok": False, "error": "BrokerError", "message": str(e)}, 502)
            except (KeyError, TypeError, ValueError) as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 400)
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        if path == "/api/markets/decide":   # US / MY card approval (strategy/market_track.py)
            try:
                rec = self._read_json()
                if str(BASE) not in sys.path:
                    sys.path.insert(0, str(BASE))
                from data.markets import get_market
                from strategy.market_track import update_card_decision
                result = update_card_decision(get_market(str(rec.get("market", ""))), str(rec.get("code", "")),
                                              str(rec.get("action", "")), str(rec.get("note") or ""))
                return self._send_json({"ok": True, **result})
            except (KeyError, ValueError) as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 400)
            except Exception as e:
                return self._send_json({"ok": False, "error": type(e).__name__, "message": str(e)}, 500)
        return self._send_json({"error": f"未知路由 {path}"}, 404)


def main():
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else PORT
    srv = Server(("127.0.0.1", port), Handler)
    print(f"Server running: http://127.0.0.1:{port}/  (Ctrl+C to quit)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
