# ============================================================================
# NOVUX ARES 2.0 // VERCEL SERVERLESS ENDPOINT: /api/analyze
# ============================================================================
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

API_DIR = os.path.dirname(os.path.abspath(__file__))
if API_DIR not in sys.path:
    sys.path.insert(0, API_DIR)

from market_engine import analyze_product_opportunity, is_safe_target_url  # noqa: E402

_CORS_ORIGIN_RE = re.compile(
    r"^(https://([a-zA-Z0-9-]+\.)?(novuxops\.com|vercel\.app)|http://(localhost|127\.0\.0\.1)(:\d+)?)$"
)


def _cors_origin(origin: str | None) -> str | None:
    if not origin:
        return None
    origin = origin.strip()
    extra = [o.strip() for o in os.getenv("NOVUX_ALLOWED_ORIGINS", "").split(",") if o.strip()]
    if origin in extra or _CORS_ORIGIN_RE.match(origin):
        return origin
    return None


def _safe_int(val, default: int = 0) -> int:
    try:
        if val is None or val == "":
            return default
        return int(round(float(val)))
    except Exception:
        return default


class handler(BaseHTTPRequestHandler):
    def _send_cors(self):
        allowed = _cors_origin(self.headers.get("Origin"))
        if allowed:
            self.send_header("Access-Control-Allow-Origin", allowed)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._send_cors()
        self.end_headers()
        self.wfile.write(body)

    def _execute(self, params: dict):
        raw_url = str(params.get("url") or "").strip()
        query_override = str(params.get("query") or params.get("title") or "").strip()

        if raw_url:
            if not raw_url.startswith(("http://", "https://")):
                raw_url = "https://" + raw_url
            safe, reason = is_safe_target_url(raw_url)
            if not safe:
                self._send_json(403, {"status": "error", "message": reason})
                return

        if not raw_url and not query_override:
            self._send_json(400, {
                "status": "error",
                "message": "Pega el enlace de un producto o escribe el nombre del producto a analizar.",
            })
            return

        ship_raw = params.get("shipping_cop")
        ship_val = None if (ship_raw is None or ship_raw == "") else _safe_int(ship_raw, 15000)

        result = analyze_product_opportunity(
            url=raw_url,
            query_override=query_override,
            price_override_cop=_safe_int(params.get("price_cop"), 0),
            channel=str(params.get("channel") or "mercadolibre_clasica").strip(),
            shipping_cop=ship_val,
            ads_cpa_cop=_safe_int(params.get("ads_cpa_cop"), 12000),
            extra_cost_cop=_safe_int(params.get("extra_cost_cop"), 0),
            custom_sell_price_cop=_safe_int(params.get("custom_sell_price_cop"), 0),
        )
        self._send_json(200, result)

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        params = {k: (v[0] if v else "") for k, v in qs.items()}
        self._execute(params)

    def do_POST(self):
        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length) if content_length > 0 else b"{}"
        try:
            params = json.loads(post_data.decode("utf-8"))
        except Exception:
            params = {}
        self._execute(params if isinstance(params, dict) else {})


app = handler
