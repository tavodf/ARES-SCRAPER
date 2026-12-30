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

from urllib.parse import parse_qs, urlparse

from market_engine import CHANNEL_PRESETS, get_trm_info  # noqa: E402

_CORS_ORIGIN_RE = re.compile(
    r"^(https://([a-zA-Z0-9-]+\.)?(novuxops\.com|vercel\.app)|http://(localhost|127\.0\.0\.1)(:\d+)?)$"
)


class handler(BaseHTTPRequestHandler):
    def _send_cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors()
        self.end_headers()

    def do_GET(self):
        qs = parse_qs(urlparse(self.path).query)
        force = (qs.get("refresh_trm", ["0"])[0] or "0") in ("1", "true", "yes")
        trm = get_trm_info(force_refresh=force)
        payload = {
            "status": "ok",
            "engine": "NOVUX ARES 2.0",
            "fx_usd_cop": trm["rate"],
            "trm_date": trm["date"],
            "trm_source": trm["source"],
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
