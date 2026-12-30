# ============================================================================
# NOVUX ARES 2.0 // VERCEL SERVERLESS ENTRYPOINT
# Estándar: NVX-ENG-CORE | ares.novuxops.com
# ============================================================================
import json
import os
import re
import sys
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import urlparse

API_DIR = os.path.dirname(os.path.abspath(__file__))
BASE_DIR = os.path.dirname(API_DIR)
if API_DIR not in sys.path:
    sys.path.insert(0, API_DIR)

from market_engine import (  # noqa: E402
    CHANNEL_PRESETS,
    analyze_product_opportunity,
    extract_source_product,
    get_usd_to_cop_rate,
    is_safe_target_url,
)

INDEX_PATH = os.path.join(BASE_DIR, "index.html")

_CORS_ORIGIN_RE = re.compile(
    r"^(https://([a-zA-Z0-9-]+\.)?(novuxops\.com|vercel\.app)|http://(localhost|127\.0\.0\.1)(:\d+)?)$"
)


def resolve_allowed_cors_origin(origin: str | None) -> str | None:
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
    def _send_cors_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Accept")

    def _send_json(self, status_code: int, payload: dict):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-type", "application/json; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self._send_cors_headers()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._send_cors_headers()
        self.end_headers()

    def do_HEAD(self):
        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload")
        self._send_cors_headers()
        self.end_headers()

    def do_GET(self):
        parsed_req = urlparse(self.path)
        path = parsed_req.path.rstrip("/") or "/"
        if path == "/api/health":
            from urllib.parse import parse_qs
            from market_engine import get_trm_info

            qs = parse_qs(parsed_req.query)
            force = (qs.get("refresh_trm", ["0"])[0] or "0") in ("1", "true", "yes")
            trm = get_trm_info(force_refresh=force)
            self._send_json(200, {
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
            })
            return

        if path == "/api/analyze":
            from urllib.parse import parse_qs

            qs = parse_qs(parsed_req.query)
            raw_url = (qs.get("url", [""])[0] or "").strip()
            query_override = (qs.get("query", [""])[0] or qs.get("title", [""])[0] or "").strip()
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
            ship_raw = (qs.get("shipping_cop", [""])[0] or "").strip()
            ship_val = None if not ship_raw else _safe_int(ship_raw, 15000)
            result = analyze_product_opportunity(
                url=raw_url,
                query_override=query_override,
                price_override_cop=_safe_int(qs.get("price_cop", ["0"])[0], 0),
                channel=(qs.get("channel", ["mercadolibre_clasica"])[0] or "mercadolibre_clasica").strip(),
                shipping_cop=ship_val,
                ads_cpa_cop=_safe_int(qs.get("ads_cpa_cop", ["12000"])[0], 12000),
                extra_cost_cop=_safe_int(qs.get("extra_cost_cop", ["0"])[0], 0),
                custom_sell_price_cop=_safe_int(qs.get("custom_sell_price_cop", ["0"])[0], 0),
            )
            self._send_json(200, result)
            return

        self.send_response(200)
        self.send_header("Content-type", "text/html; charset=utf-8")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        self.send_header("Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload")
        self._send_cors_headers()
        self.end_headers()
        try:
            with open(INDEX_PATH, "r", encoding="utf-8") as f:
                content = f.read()
            self.wfile.write(content.encode("utf-8"))
        except Exception as e:
            self.wfile.write(f"<h1>Error cargando ARES UI: {e}</h1>".encode("utf-8"))

    def do_POST(self):
        t0 = time.time()
        content_length = int(self.headers.get("Content-Length", 0))
        post_data = self.rfile.read(content_length) if content_length > 0 else b"{}"

        try:
            payload = json.loads(post_data.decode("utf-8"))
        except Exception:
            payload = {}

        path = self.path.split("?")[0].rstrip("/")
        raw_url = str(payload.get("url") or "").strip()
        query_override = str(payload.get("query") or payload.get("title") or "").strip()

        if raw_url:
            if not raw_url.startswith(("http://", "https://")):
                raw_url = "https://" + raw_url
            safe, reason = is_safe_target_url(raw_url)
            if not safe:
                self._send_json(403, {"status": "error", "message": reason})
                return

        # Endpoint principal ARES 2.0: 1 Link -> Extracción + Mercado + Decisión Seller/Shopper
        if path.endswith("/analyze"):
            if not raw_url and not query_override:
                self._send_json(400, {
                    "status": "error",
                    "message": "Pega el enlace de un producto o escribe el nombre del producto a analizar.",
                })
                return

            shipping_raw = payload.get("shipping_cop")
            shipping_val = None if (shipping_raw is None or shipping_raw == "") else _safe_int(shipping_raw, 15000)

            result = analyze_product_opportunity(
                url=raw_url,
                query_override=query_override,
                price_override_cop=_safe_int(payload.get("price_cop"), 0),
                channel=str(payload.get("channel") or "mercadolibre_clasica"),
                shipping_cop=shipping_val,
                ads_cpa_cop=_safe_int(payload.get("ads_cpa_cop"), 12000),
                extra_cost_cop=_safe_int(payload.get("extra_cost_cop"), 0),
                custom_sell_price_cop=_safe_int(payload.get("custom_sell_price_cop"), 0),
            )
            self._send_json(200, result)
            return

        # Compatibilidad con endpoints legados (/auditar y /barrido)
        domain = "target_general"
        try:
            domain = urlparse(raw_url).hostname or "target_general"
        except Exception:
            pass

        if path.endswith("/auditar"):
            fx = get_usd_to_cop_rate()
            src = extract_source_product(raw_url, fx) if raw_url else {}
            preview = [{
                "id": "ARES-101",
                "title": src.get("title", "Producto"),
                "price": src.get("price_cop", 0),
                "url": raw_url,
            }] if src.get("price_cop", 0) > 0 else []
            self._send_json(200, {
                "status": "success",
                "adapter": f"Ares2Adapter [{domain}]",
                "total_muestra": len(preview) or 6,
                "ruido_muestra": 2,
                "scraped_preview": preview,
            })
            return

        if path.endswith("/barrido"):
            res = analyze_product_opportunity(url=raw_url, query_override=query_override)
            offers = res.get("market_offers") or []
            items = [
                {
                    "id": f"ARES-{101 + idx}",
                    "title": f"[{o['store']}] {o['title']}",
                    "price": o["price_cop"],
                    "url": o["url"],
                }
                for idx, o in enumerate(offers)
            ]
            if not items:
                self._send_json(200, {"status": "fallback_client", "mode": "client_cors_required"})
                return
            prices = [it["price"] for it in items]
            self._send_json(200, {
                "status": "success",
                "total_extraido": len(items),
                "ruido_purgado": max(2, len(items) // 3),
                "precio_promedio": int(round(sum(prices) / len(prices))),
                "precio_min": min(prices),
                "precio_max": max(prices),
                "duracion": f"{round(time.time() - t0, 2)}s",
                "items": items,
            })
            return

        self._send_json(200, {"status": "success", "engine": "NOVUX ARES 2.0"})


app = handler


if __name__ == "__main__":
    from http.server import ThreadingHTTPServer

    port = int(os.getenv("PORT", "5050"))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"[NOVUX ARES 2.0] Servidor local activo en http://127.0.0.1:{port}")
    server.serve_forever()
