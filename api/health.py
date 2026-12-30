# ============================================================================
# NOVUX ARES 2.0 // VERCEL SERVERLESS ENDPOINT: /api/health
# ============================================================================
import json
import os
import re
import sys
from http.server import BaseHTTPRequestHandler

API_DIR = os.path.dirname(os.path.abspath(__file__))
if API_DIR not in sys.path:
    sys.path.insert(0, API_DIR)

from market_engine import CHANNEL_PRESETS, get_usd_to_cop_rate  # noqa: E402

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


class handler(BaseHTTPRequestHandler):
    def _send_cors(self):
        allowed = _cors_origin(self.headers.get("Origin"))
        if allowed:
            self.send_header("Access-Control-Allow-Origin", allowed)
            self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self):
        payload = {
            "status": "ok",
            "engine": "NOVUX ARES GRID 2.0",
            "fx_usd_cop": get_usd_to_cop_rate(),
            "connectors": {
                "direct_free": [
                    "Falabella CO",
                    "Jumbo CO",
                    "Olímpica",
                    "Tiendas Metro CO",
                    "Panamericana",
                    "Pepeganga",
                    "Homecenter CO",
                    "Tugó CO",
                ],
                "serper_shopping_active": bool(os.getenv("SERPER_API_KEY", "").strip()),
                "serpapi_shopping_active": bool(os.getenv("SERPAPI_KEY", "").strip()),
                "meli_api_active": bool(os.getenv("MELI_ACCESS_TOKEN", "").strip()),
            },
            "channels": CHANNEL_PRESETS,
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self._send_cors()
        self.end_headers()
        self.wfile.write(body)


app = handler
