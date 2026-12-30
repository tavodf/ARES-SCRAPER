# ============================================================================
# NOVUX ARES 2.0 // MOTOR DE EXTRACCIÓN, COMPARATIVA DE MERCADO Y ARBITRAJE
# Estándar: NVX-ENG-CORE | ares.novuxops.com
# Dependencias: 100% Python Standard Library (Vercel Serverless Ready)
# ============================================================================

from __future__ import annotations

import concurrent.futures
import html as html_lib
import ipaddress
import json
import math
import os
import re
import socket
import statistics
import time
import unicodedata
import urllib.parse
import urllib.request
from typing import Any

# ----------------------------------------------------------------------------
# CONSTANTES Y CONFIGURACIÓN
# ----------------------------------------------------------------------------
DEFAULT_FX_USD_COP = 4000.0
_FX_CACHE: dict[str, Any] = {"rate": DEFAULT_FX_USD_COP, "ts": 0.0}

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
    "Accept-Language": "es-CO,es;q=0.9,en-US;q=0.7,en;q=0.6",
}

STOPWORDS = {
    "de", "la", "el", "los", "las", "un", "una", "unos", "unas", "para", "con",
    "sin", "por", "en", "y", "o", "a", "del", "al", "se", "su", "sus", "the",
    "and", "for", "with", "from", "new", "nuevo", "nueva", "original", "gratis",
    "envio", "oferta", "promo", "promocion", "descuento", "color", "negro",
    "blanco", "gris", "azul", "rojo", "verde", "rosado", "plateado", "dorado",
    "unidad", "unidades", "und", "pza", "colombia", "tienda", "oficial",
    "falabella", "mercadolibre", "exito", "alkosto", "ktronix", "jumbo",
    "olimpica", "panamericana", "homecenter", "amazon", "temu", "aliexpress",
    "comprar", "precio", "venta", "online", "web", "com", "co", "www",
}

ACCESSORY_TERMS = {
    "funda", "estuche", "carcasa", "protector", "vidrio", "templado", "cable",
    "repuesto", "almohadilla", "almohadillas", "earpad", "earpads", "correa",
    "pulso", "adaptador", "soporte", "base", "cargador", "forro", "case",
    "cover", "sleeve", "skin", "sticker", "calcomania", "manual", "control",
}

CHANNEL_PRESETS: dict[str, dict[str, Any]] = {
    "mercadolibre_clasica": {
        "label": "MercadoLibre Clásica",
        "fee_pct": 14.0,
        "default_shipping_cop": 14900,
        "notes": "Comisión estándar ~14% + envío Mercado Envíos",
    },
    "mercadolibre_premium": {
        "label": "MercadoLibre Premium (Cuotas)",
        "fee_pct": 17.5,
        "default_shipping_cop": 14900,
        "notes": "Exposición máxima + meses sin interés (~17.5%)",
    },
    "shopify_wompi": {
        "label": "Tienda Propia (Shopify + Wompi/Bold)",
        "fee_pct": 3.8,
        "default_shipping_cop": 15000,
        "notes": "Pasarela local ~3.5-3.8% + logística nacional",
    },
    "dropi_cod": {
        "label": "Dropshipping Contraentrega (Dropi/COD)",
        "fee_pct": 8.0,
        "default_shipping_cop": 18500,
        "notes": "Incluye colchón de devoluciones COD (~8%) + flete",
    },
    "whatsapp_directo": {
        "label": "Venta Directa / WhatsApp / Instagram",
        "fee_pct": 1.0,
        "default_shipping_cop": 12000,
        "notes": "Transferencia / Bre-B / Nequi (comisión mínima)",
    },
}

KNOWN_BRANDS = {
    "sony", "samsung", "apple", "xiaomi", "redmi", "poco", "motorola", "huawei",
    "lenovo", "hp", "dell", "asus", "acer", "msi", "lg", "jbl", "bose", "beats",
    "logitech", "razer", "hyperx", "corsair", "nintendo", "playstation", "xbox",
    "canon", "nikon", "gopro", "dji", "garmin", "fitbit", "amazfit", "anker",
    "ugreen", "baseus", "philips", "oster", "ninja", "kitchenaid", "black+decker",
    "hamilton", "kalley", "challenger", "whirlpool", "mabe", "haceb", "electrolux",
    "bosch", "makita", "dewalt", "stanley", "truper", "nike", "adidas", "puma",
    "reebok", "under armour", "new balance", "converse", "vans", "skechers",
    "crocs", "columbia", "north face", "casio", "seiko", "fossil", "invicta",
    "ray-ban", "oakley", "dyson", "shark", "irobot", "roborock", "epson",
    "brother", "tp-link", "ubiquiti", "sandisk", "kingston", "western digital",
    "seagate", "crucial", "intel", "amd", "nvidia", "marshall", "sennheiser",
    "skullcandy", "audio-technica", "shure", "rode", "fifine", "karcher",
    "imusa", "universal", "remington", "babyliss", "revlon", "conair", "braun",
}


# ----------------------------------------------------------------------------
# SEGURIDAD ANTI-SSRF Y UTILIDADES DE TEXTO / PRECIO
# ----------------------------------------------------------------------------
def is_safe_target_url(target_url: str) -> tuple[bool, str]:
    """Escudo Anti-SSRF NOVUX: Bloquea IPs privadas, localhost, link-local y metadata."""
    try:
        parsed = urllib.parse.urlparse(target_url)
        if parsed.scheme not in ("http", "https"):
            return False, "Esquema no permitido (solo http/https)."

        hostname = (parsed.hostname or "").strip().lower()
        if not hostname:
            return False, "Hostname no detectado."

        if (
            hostname in ("localhost", "127.0.0.1", "::1", "169.254.169.254")
            or hostname.endswith(".localhost")
            or hostname.endswith(".local")
            or hostname.endswith(".internal")
        ):
            return False, "Acceso a localhost o metadata bloqueado por política de seguridad."

        infos = socket.getaddrinfo(hostname, None)
        if not infos:
            return False, "No se pudo resolver el dominio."
        for info in infos:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_reserved
                or ip_obj.is_multicast
            ):
                return False, f"Destino en rango IP privado/restringido ({ip_str}) bloqueado."

        return True, "Destino seguro verificado."
    except Exception as exc:
        return False, f"Fallo en validación de host: {exc}"


def strip_accents(text: str) -> str:
    nfkd = unicodedata.normalize("NFKD", text or "")
    return "".join(ch for ch in nfkd if not unicodedata.combining(ch))


def normalize_text(text: str) -> str:
    cleaned = strip_accents(html_lib.unescape(text or "")).lower()
    cleaned = re.sub(r"[^a-z0-9\+\-\.\s]", " ", cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def sanitize_price(raw_val: Any) -> float:
    """Convierte cadenas de precio COP/USD ('$ 349.900', '199.99', '1.250.000') a float."""
    if raw_val is None:
        return 0.0
    if isinstance(raw_val, (int, float)):
        val = float(raw_val)
        return val if math.isfinite(val) and val > 0 else 0.0

    txt = str(raw_val).strip()
    if not txt:
        return 0.0
    m = re.search(r"(?:\$|cop|usd|us\$)?\s*(\d[\d.,]*)", txt, re.I)
    if not m:
        return 0.0
    num_str = m.group(1).strip(".,")
    if not num_str:
        return 0.0

    if "." in num_str and "," in num_str:
        if num_str.rfind(",") > num_str.rfind("."):
            cleaned = num_str.replace(".", "").replace(",", ".")
        else:
            cleaned = num_str.replace(",", "")
        try:
            return float(cleaned)
        except Exception:
            return 0.0

    if "." in num_str:
        parts = num_str.split(".")
        if len(parts) > 2 or (len(parts[1]) == 3 and int(parts[0] or "0") > 0):
            try:
                return float("".join(parts))
            except Exception:
                return 0.0
        try:
            return float(num_str)
        except Exception:
            return 0.0

    if "," in num_str:
        parts = num_str.split(",")
        if len(parts) > 2 or (len(parts[1]) == 3 and int(parts[0] or "0") > 0):
            try:
                return float("".join(parts))
            except Exception:
                return 0.0
        try:
            return float(num_str.replace(",", "."))
        except Exception:
            return 0.0

    try:
        return float(num_str)
    except Exception:
        return 0.0


def get_trm_info(force_refresh: bool = False) -> dict[str, Any]:
    """Obtiene la TRM oficial vigente de Colombia (Superfinanciera vía datos.gov.co) con fallback."""
    now = time.time()
    if not force_refresh and _FX_CACHE.get("ts") and (now - float(_FX_CACHE["ts"])) < 1800:
        return {
            "rate": float(_FX_CACHE["rate"]),
            "date": str(_FX_CACHE.get("date") or ""),
            "source": str(_FX_CACHE.get("source") or "Superfinanciera CO"),
        }

    # 1. Fuente oficial diaria: Datos Abiertos Colombia (TRM Superfinanciera)
    try:
        trm_url = "https://www.datos.gov.co/resource/32sa-8pi3.json?$order=vigenciadesde%20DESC&$limit=1"
        req = urllib.request.Request(
            trm_url,
            headers={"User-Agent": HTTP_HEADERS["User-Agent"], "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=4.0) as resp:
            rows = json.loads(resp.read().decode("utf-8", errors="ignore"))
            if isinstance(rows, list) and rows:
                val = float(rows[0].get("valor") or 0)
                vig = str(rows[0].get("vigenciadesde") or "")[:10]
                if 2500 <= val <= 7000:
                    _FX_CACHE.update({
                        "rate": round(val, 2),
                        "date": vig,
                        "source": "TRM Oficial CO (Superfinanciera)",
                        "ts": now,
                    })
                    return {
                        "rate": float(_FX_CACHE["rate"]),
                        "date": vig,
                        "source": str(_FX_CACHE["source"]),
                    }
    except Exception:
        pass

    # 2. Fallback internacional USD -> COP
    try:
        req = urllib.request.Request(
            "https://open.er-api.com/v6/latest/USD",
            headers={"User-Agent": HTTP_HEADERS["User-Agent"], "Accept": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="ignore"))
            cop = float(data.get("rates", {}).get("COP") or 0)
            if 2500 <= cop <= 7000:
                _FX_CACHE.update({
                    "rate": round(cop, 2),
                    "date": time.strftime("%Y-%m-%d"),
                    "source": "Mercado FX USD/COP",
                    "ts": now,
                })
                return {
                    "rate": float(_FX_CACHE["rate"]),
                    "date": str(_FX_CACHE["date"]),
                    "source": str(_FX_CACHE["source"]),
                }
    except Exception:
        pass

    return {
        "rate": float(_FX_CACHE.get("rate") or DEFAULT_FX_USD_COP),
        "date": str(_FX_CACHE.get("date") or time.strftime("%Y-%m-%d")),
        "source": str(_FX_CACHE.get("source") or "Referencia COP"),
    }


def get_usd_to_cop_rate(force_refresh: bool = False) -> float:
    return float(get_trm_info(force_refresh=force_refresh)["rate"])


def detect_currency(domain: str, raw_currency: str | None, price_val: float) -> str:
    cur = (raw_currency or "").strip().upper()
    if cur in ("COP", "USD", "EUR", "MXN", "ARS", "CLP"):
        return cur
    dom = (domain or "").lower()
    if any(k in dom for k in ("amazon.com", "temu.com", "aliexpress.com", "ebay.com", "walmart.com", "bestbuy.com")):
        if not dom.endswith(".co") and price_val < 5000:
            return "USD"
    if dom.endswith(".co") or any(k in dom for k in ("falabella.com.co", "exito.com", "alkosto.com", "ktronix.com", "jumbocolombia", "olimpica", "panamericana", "homecenter", "mercadolibre.com.co")):
        return "COP"
    if 0 < price_val < 2500:
        return "USD"
    return "COP"


def to_cop(price_val: float, currency: str, fx_rate: float) -> int:
    if price_val <= 0:
        return 0
    if currency == "USD":
        return int(round(price_val * fx_rate))
    if currency == "EUR":
        return int(round(price_val * fx_rate * 1.08))
    return int(round(price_val))


def detect_brand(title: str, explicit_brand: str = "") -> str:
    if explicit_brand:
        cleaned = re.sub(r"\s+", " ", str(explicit_brand)).strip()
        if cleaned and cleaned.lower() not in ("generico", "genérico", "sin marca", "other", "none"):
            return cleaned
    norm = f" {normalize_text(title)} "
    for brand in sorted(KNOWN_BRANDS, key=len, reverse=True):
        if f" {brand} " in norm:
            return brand.upper() if len(brand) <= 3 else brand.title()
    return ""


def _extract_model_signature(norm_text: str) -> list[str]:
    """Detecta firmas de modelo (ej. rtx 5060 ti, rx 7800 xt, wh-1000xm5, mx master 3s, galaxy s24)."""
    sigs: list[str] = []
    # Patrones multi-token de hardware/electrónica (GPU, CPU, teléfonos, consolas, etc.)
    for m in re.finditer(
        r"\b(rtx|gtx|rx|arc|ryzen|core|i[3579]|iphone|ipad|galaxy|redmi|poco|pixel|macbook|ps[45]|xbox|wh|wf|mx|airpods|buds|watch)\s*[-]?(\d{2,4}[a-z]{0,3})(?:\s+(ti|super|xt|xtx|pro|max|ultra|plus|mini|se|fe|lite|air|slim))?\b",
        norm_text,
        re.I,
    ):
        parts = [p.lower() for p in m.groups() if p]
        for p in parts:
            if p not in sigs:
                sigs.append(p)
    # Códigos alfanuméricos compactos (ej. wh-ch730n, b550m, a55, 3s)
    for tok in norm_text.split():
        if re.search(r"[a-z]", tok) and re.search(r"\d", tok) and len(tok) <= 14:
            if not re.fullmatch(r"\d+(gb|tb|mb|w|v|hz|mm|cm|ml|kg|l|oz|mah|p|k|g)", tok):
                if tok not in sigs:
                    sigs.append(tok)
    return sigs


def build_canonical_query(title: str, brand: str = "") -> str:
    """Construye una consulta limpia y precisa preservando marca + firma de modelo + categoría."""
    norm = normalize_text(title)
    brand_norm = normalize_text(brand)
    model_sigs = _extract_model_signature(norm)

    raw_tokens = norm.split()
    clean_tokens: list[str] = []
    seen: set[str] = set()
    noise_extra = {
        "lista", "listo", "sff", "pcie", "axial", "bios", "dual", "ventiladores",
        "tecnologia", "ranuras", "hdmi", "dp", "gddr7", "gddr6", "gddr6x", "edition",
        "edicion", "version", "series", "serie", "generacion", "gen", "compatible",
    }
    for tok in raw_tokens:
        if len(tok) <= 1 and not tok.isdigit():
            continue
        if tok in STOPWORDS or tok in noise_extra:
            continue
        if re.fullmatch(r"\d{6,}", tok):
            continue
        if tok not in seen:
            seen.add(tok)
            clean_tokens.append(tok)

    selected: list[str] = []

    def add_tok(t: str) -> None:
        if t and t not in selected:
            selected.append(t)

    # 1. Si hay firma de modelo clara (ej. rtx 5060 ti), darle máxima prioridad junto con categoría/marca
    if model_sigs:
        # Categoría clave antes/después del modelo si existe
        for cat_pair in (("tarjeta", "grafica"), ("tarjeta", "video"), ("freidora", "aire"), ("audifonos",), ("celular",), ("portatil",), ("monitor",), ("teclado",), ("mouse",), ("impresora",), ("televisor",), ("parlante",)):
            if all(w in clean_tokens for w in cat_pair):
                for w in cat_pair:
                    add_tok(w)
                break
        if brand_norm:
            add_tok(brand_norm)
        for ms in model_sigs[:3]:
            add_tok(ms)
        return " ".join(selected[:6]).strip()

    # 2. Sin código de modelo: marca + sustantivos principales
    if brand_norm:
        add_tok(brand_norm)
    for tok in clean_tokens:
        add_tok(tok)
        if len(selected) >= 5:
            break

    return " ".join(selected[:5]).strip()


def extract_title_from_url_slug(url: str) -> str:
    """Si un sitio bloquea datacenter IPs, extrae el título probable del slug de la URL."""
    parsed = urllib.parse.urlparse(url)
    segments = [urllib.parse.unquote(s) for s in parsed.path.split("/") if s]
    candidates = []
    skip_words = {
        "p", "dp", "gp", "product", "products", "producto", "item",
        "falabella-co", "articulo", "page", "category", "categoria",
        "homecenter-co", "co", "es", "s", "search",
    }
    for seg in segments:
        low = seg.lower()
        if low in skip_words:
            continue
        if re.fullmatch(r"[bB]0[0-9A-Za-z]{8}", seg):
            # ASIN de Amazon
            continue
        if re.fullmatch(r"\d{5,}", seg):
            continue
        cleaned = re.sub(r"_(?:JM|jm).*$", "", seg)
        cleaned = re.sub(r"\b(?:mco|mla|mlm|mlc|mpe)[-\s]?\d+\b", "", cleaned, flags=re.I)
        cleaned = re.sub(r"[-_]+", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if len(cleaned) >= 4:
            candidates.append(cleaned)
    if not candidates:
        qs = urllib.parse.parse_qs(parsed.query)
        for key in ("q", "text", "Ntt", "k", "query"):
            if qs.get(key):
                return qs[key][0].strip()
        return ""
    best = max(candidates, key=len)
    return best.title()


def fetch_url_text(url: str, timeout: float = 6.5, extra_headers: dict[str, str] | None = None) -> tuple[int, str]:
    headers = dict(HTTP_HEADERS)
    if extra_headers:
        headers.update(extra_headers)
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read(3 * 1024 * 1024)  # límite seguro 3 MB
        return getattr(resp, "status", 200), raw.decode("utf-8", errors="replace")


# ----------------------------------------------------------------------------
# CAPA 1: EXTRACTOR DE PRODUCTO ORIGEN (DESDE 1 LINK)
# ----------------------------------------------------------------------------
def _walk_json_ld_products(node: Any, out: list[dict[str, Any]]) -> None:
    if isinstance(node, list):
        for el in node:
            _walk_json_ld_products(el, out)
        return
    if not isinstance(node, dict):
        return
    t = node.get("@type")
    t_str = " ".join(t) if isinstance(t, list) else str(t or "")
    if "Product" in t_str and node.get("name"):
        offers = node.get("offers")
        price_val = 0.0
        currency = ""
        if isinstance(offers, dict):
            price_val = sanitize_price(offers.get("price") or offers.get("lowPrice"))
            currency = str(offers.get("priceCurrency") or "")
        elif isinstance(offers, list):
            for of in offers:
                if isinstance(of, dict):
                    p = sanitize_price(of.get("price") or of.get("lowPrice"))
                    if p > 0:
                        price_val = p
                        currency = str(of.get("priceCurrency") or "")
                        break
        brand_raw = node.get("brand")
        brand_name = brand_raw.get("name") if isinstance(brand_raw, dict) else str(brand_raw or "")
        img_raw = node.get("image")
        if isinstance(img_raw, list) and img_raw:
            img_url = img_raw[0].get("url") if isinstance(img_raw[0], dict) else str(img_raw[0])
        elif isinstance(img_raw, dict):
            img_url = str(img_raw.get("url") or "")
        else:
            img_url = str(img_raw or "")

        out.append({
            "title": html_lib.unescape(re.sub(r"\s+", " ", str(node.get("name"))).strip()),
            "brand": html_lib.unescape(brand_name).strip(),
            "price": price_val,
            "currency": currency,
            "image_url": img_url,
            "sku": str(node.get("sku") or node.get("gtin13") or node.get("mpn") or ""),
        })

    for key in ("@graph", "mainEntity", "itemListElement"):
        val = node.get(key)
        if val:
            _walk_json_ld_products(val, out)


def extract_source_product(
    target_url: str,
    fx_rate: float,
    override_title: str = "",
    override_price_cop: int = 0,
) -> dict[str, Any]:
    """Extrae la ficha canónica del producto a partir de 1 link (con fallbacks resilientes)."""
    url = target_url.strip()
    if url and not url.startswith(("http://", "https://")):
        url = "https://" + url

    parsed = urllib.parse.urlparse(url) if url else None
    domain = (parsed.hostname or "").replace("www.", "").lower() if parsed else "manual"
    store_name = domain.split(".")[0].title() if domain and domain != "manual" else "Entrada Directa"

    title = ""
    brand = ""
    price_val = 0.0
    list_price_val = 0.0
    currency = "COP"
    image_url = ""
    sku = ""
    extraction_method = "direct_html"
    warnings: list[str] = []

    if url:
        # 1.0 Detectar si el link pegado es una URL de búsqueda (/s?k=, /search?text=, ?Ntt=, ?q=)
        qs_map = urllib.parse.parse_qs(parsed.query)
        search_param_val = ""
        for sp_key in ("k", "q", "Ntt", "text", "query", "keyword", "search"):
            if qs_map.get(sp_key) and qs_map[sp_key][0].strip():
                search_param_val = qs_map[sp_key][0].strip()
                break
        is_search_url = bool(
            search_param_val
            and (
                parsed.path.rstrip("/").lower() in ("/s", "/search", "/buscar", "/falabella-co/search")
                or "/search" in parsed.path.lower()
                or parsed.path.lower().startswith("/s/")
            )
        )
        if is_search_url:
            title = re.sub(r"\s+", " ", search_param_val).strip().title()
            extraction_method = "search_url_query"

        # 1A. Intento rápido para tiendas Shopify (/products/<handle>.json)
        if not is_search_url and "/products/" in parsed.path:
            try:
                base_path = parsed.path.split("?")[0].rstrip("/")
                json_url = f"{parsed.scheme}://{parsed.netloc}{base_path}.json"
                _, body = fetch_url_text(json_url, timeout=4.5, extra_headers={"Accept": "application/json"})
                data = json.loads(body)
                prod = data.get("product")
                if isinstance(prod, dict) and prod.get("title"):
                    title = str(prod.get("title")).strip()
                    brand = str(prod.get("vendor") or "").strip()
                    variants = prod.get("variants") or []
                    if variants and isinstance(variants[0], dict):
                        price_val = sanitize_price(variants[0].get("price"))
                        list_price_val = sanitize_price(variants[0].get("compare_at_price"))
                        sku = str(variants[0].get("sku") or "")
                    imgs = prod.get("images") or []
                    if imgs and isinstance(imgs[0], dict):
                        image_url = str(imgs[0].get("src") or "")
                    extraction_method = "shopify_json"
            except Exception:
                pass

        # 1B. Fetch HTML principal + JSON-LD + __NEXT_DATA__ + OpenGraph
        if not is_search_url and (not title or price_val <= 0):
            html_body = ""
            try:
                _, html_body = fetch_url_text(url, timeout=6.5)
            except Exception as exc:
                warnings.append(f"El sitio origen aplicó restricción HTTP ({exc.__class__.__name__}); se activó extracción inteligente desde URL.")

            if html_body:
                # Falabella __NEXT_DATA__ product page
                if "falabella.com" in domain and "__NEXT_DATA__" in html_body:
                    m_nd = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>([\s\S]*?)</script>', html_body)
                    if m_nd:
                        try:
                            nd = json.loads(m_nd.group(1))
                            pd = nd.get("props", {}).get("pageProps", {}).get("productData", {})
                            if isinstance(pd, dict) and pd.get("name"):
                                title = str(pd.get("name")).strip()
                                brand = str(pd.get("brandName") or "").strip()
                                sku = str(pd.get("id") or "")
                                variants = pd.get("variants") or []
                                if variants:
                                    v0 = variants[0]
                                    medias = v0.get("medias") or []
                                    if medias and isinstance(medias[0], dict):
                                        image_url = str(medias[0].get("url") or "")
                                    for pr in v0.get("prices") or []:
                                        arr = pr.get("price") or []
                                        if arr:
                                            p_num = sanitize_price(arr[0])
                                            if pr.get("crossed"):
                                                list_price_val = max(list_price_val, p_num)
                                            elif price_val <= 0 or p_num < price_val:
                                                price_val = p_num
                                extraction_method = "falabella_next_data"
                        except Exception:
                            pass

                # JSON-LD Schema.org
                if not title or price_val <= 0:
                    ld_blocks = re.findall(
                        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>',
                        html_body,
                        re.I,
                    )
                    ld_products: list[dict[str, Any]] = []
                    for blk in ld_blocks:
                        try:
                            _walk_json_ld_products(json.loads(blk.strip()), ld_products)
                        except Exception:
                            pass
                    if ld_products:
                        p0 = ld_products[0]
                        title = title or p0.get("title", "")
                        brand = brand or p0.get("brand", "")
                        if price_val <= 0 and p0.get("price", 0) > 0:
                            price_val = float(p0["price"])
                            currency = p0.get("currency") or currency
                        image_url = image_url or p0.get("image_url", "")
                        sku = sku or p0.get("sku", "")
                        extraction_method = "json_ld_schema"

                # OpenGraph & Meta tags fallback (descartando títulos genéricos de muro anti-bot)
                generic_wall_titles = {
                    "mercado libre", "mercadolibre", "amazon", "amazon.com", "amazon.com:",
                    "temu", "aliexpress", "falabella", "falabella.com", "exito", "alkosto",
                    "just a moment", "access denied", "attention required", "robot check",
                    "captcha", "security check", "pardon our interruption",
                }
                if not title:
                    for pat in (
                        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
                        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
                        r"<h1[^>]*>([\s\S]*?)</h1>",
                        r"<title[^>]*>([\s\S]*?)</title>",
                    ):
                        m = re.search(pat, html_body, re.I)
                        if m:
                            cand = html_lib.unescape(re.sub(r"<[^>]+>", " ", m.group(1)))
                            cand = re.sub(r"\s+", " ", cand).strip()
                            cand_low = normalize_text(cand)
                            if len(cand) >= 4 and cand_low not in generic_wall_titles and not any(
                                gw in cand_low for gw in ("just a moment", "access denied", "robot check", "attention required", "captcha")
                            ):
                                title = cand
                                break
                if not image_url:
                    img_patterns = [
                        r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
                        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
                        r'"hiRes"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"',
                        r'data-old-hires=["\'](https://[^"\']+)["\']',
                        r'"large"\s*:\s*"(https://m\.media-amazon\.com/images/I/[^"]+)"',
                        r'id=["\']landingImage["\'][^>]*src=["\'](https://[^"\']+)["\']',
                    ]
                    for ipat in img_patterns:
                        m_img = re.search(ipat, html_body, re.I)
                        if m_img:
                            image_url = m_img.group(1).strip()
                            break
                if price_val <= 0:
                    if "amazon." in domain:
                        # Selectores específicos de precio real de Amazon (nunca regex genérico de scripts)
                        for pat in (
                            r'"priceAmount"\s*:\s*(\d+(?:\.\d{1,2})?)',
                            r'class=["\']a-offscreen["\'][^>]*>\s*(?:US\$|\$|USD)\s*(\d[\d,]*\.\d{2})\s*<',
                            r'"buyingPrice"\s*:\s*(\d+(?:\.\d{1,2})?)',
                        ):
                            m_ap = re.search(pat, html_body, re.I)
                            if m_ap:
                                val = sanitize_price(m_ap.group(1))
                                if 5 <= val <= 25000:
                                    price_val = val
                                    currency = "USD"
                                    extraction_method = "amazon_price"
                                    break
                    else:
                        for pat in (
                            r'<meta[^>]+property=["\']product:price:amount["\'][^>]+content=["\']([^"\']+)["\']',
                            r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']product:price:amount["\']',
                            r'(?:COP|\$)\s*(\d{2,3}(?:[.,]\d{3})+)',
                        ):
                            m_p = re.search(pat, html_body, re.I)
                            if m_p:
                                val = sanitize_price(m_p.group(1))
                                if val >= 15000:
                                    price_val = val
                                    break
                    m_cur = re.search(
                        r'<meta[^>]+property=["\']product:price:currency["\'][^>]+content=["\']([^"\']+)["\']',
                        html_body,
                        re.I,
                    )
                    if m_cur and not ("amazon." in domain and currency == "USD"):
                        currency = m_cur.group(1).strip().upper()

        # 1C. Fallback desde slug de la URL si el sitio devolvió captcha/403
        if not title:
            slug_title = extract_title_from_url_slug(url)
            if slug_title:
                title = slug_title
                extraction_method = "url_slug_fallback"

    # Aplicar overrides del usuario si fueron enviados
    if override_title.strip():
        title = override_title.strip()
        extraction_method = "manual_override" if not url else f"{extraction_method}+override"

    currency = detect_currency(domain, currency, price_val)
    price_cop = to_cop(price_val, currency, fx_rate)
    list_price_cop = to_cop(list_price_val, currency, fx_rate) if list_price_val > price_val else 0

    if override_price_cop > 0:
        price_cop = int(override_price_cop)
        price_val = float(override_price_cop)
        currency = "COP"

    brand = detect_brand(title, brand)
    canonical_query = build_canonical_query(title, brand)

    discount_pct = 0
    if list_price_cop > price_cop > 0:
        discount_pct = int(round(((list_price_cop - price_cop) / list_price_cop) * 100))

    return {
        "url": url,
        "domain": domain,
        "store_name": store_name,
        "title": title or "Producto sin título detectado",
        "brand": brand,
        "sku": sku,
        "image_url": image_url,
        "currency": currency,
        "price_original": round(price_val, 2),
        "price_cop": price_cop,
        "price_usd": round(price_cop / fx_rate, 2) if price_cop > 0 else 0.0,
        "list_price_cop": list_price_cop,
        "discount_pct": discount_pct,
        "canonical_query": canonical_query,
        "extraction_method": extraction_method,
        "needs_manual_price": price_cop <= 0,
        "warnings": warnings,
    }


# ----------------------------------------------------------------------------
# CAPA 2: CONECTORES GRATUITOS / DIRECTOS + HOOKS DE SHOPPING API POR ENV VAR
# ----------------------------------------------------------------------------
def _search_falabella_co(query: str, fx_rate: float) -> tuple[list[dict[str, Any]], str]:
    url = f"https://www.falabella.com.co/falabella-co/search?Ntt={urllib.parse.quote_plus(query)}"
    _, html_body = fetch_url_text(url, timeout=5.5)
    m = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>([\s\S]*?)</script>', html_body)
    if not m:
        return [], "Sin bloque __NEXT_DATA__"
    data = json.loads(m.group(1))
    results = data.get("props", {}).get("pageProps", {}).get("results") or []
    offers: list[dict[str, Any]] = []
    for item in results[:18]:
        title = str(item.get("displayName") or "").strip()
        if not title:
            continue
        prices = item.get("prices") or []
        best_p = 0.0
        list_p = 0.0
        for pr in prices:
            arr = pr.get("price") or []
            if not arr:
                continue
            val = sanitize_price(arr[0])
            if val <= 0:
                continue
            if pr.get("crossed"):
                list_p = max(list_p, val)
            elif best_p <= 0 or val < best_p:
                best_p = val
        if best_p <= 0:
            continue
        seller = str(item.get("sellerName") or "Falabella").strip()
        medias = item.get("mediaUrls") or []
        img = str(medias[0]) if medias else ""
        item_url = str(item.get("url") or url)
        if item_url.startswith("/"):
            item_url = "https://www.falabella.com.co" + item_url
        price_cop = int(round(best_p))
        offers.append({
            "store": "Falabella CO",
            "seller": seller,
            "channel_type": "marketplace" if seller.lower() != "falabella" else "retail",
            "title": title,
            "brand": str(item.get("brand") or "").strip(),
            "price_cop": price_cop,
            "price_usd": round(price_cop / fx_rate, 2),
            "list_price_cop": int(round(list_p)) if list_p > best_p else 0,
            "image_url": img,
            "url": item_url,
            "in_stock": True,
            "source_connector": "falabella_direct",
        })
    return offers, "ok"


def _search_vtex_intelligent(store_label: str, base_url: str, connector_id: str, query: str, fx_rate: float) -> tuple[list[dict[str, Any]], str]:
    q = urllib.parse.quote(query)
    url = f"{base_url}/api/io/_v/api/intelligent-search/product_search/trade-policy/1?query={q}&count=10"
    _, body = fetch_url_text(url, timeout=5.0, extra_headers={"Accept": "application/json"})
    data = json.loads(body)
    products = data.get("products") or []
    offers: list[dict[str, Any]] = []
    for prod in products[:10]:
        title = str(prod.get("productName") or "").strip()
        if not title:
            continue
        items = prod.get("items") or []
        if not items:
            continue
        it0 = items[0]
        sellers = it0.get("sellers") or []
        price_cop = 0
        list_cop = 0
        seller_name = store_label
        in_stock = True
        for sel in sellers:
            comm = sel.get("commertialOffer") or {}
            p = int(round(sanitize_price(comm.get("Price"))))
            lp = int(round(sanitize_price(comm.get("ListPrice"))))
            avail = int(comm.get("AvailableQuantity") or 0)
            if p > 0 and (price_cop == 0 or p < price_cop):
                price_cop = p
                list_cop = lp if lp > p else 0
                seller_name = str(sel.get("sellerName") or store_label)
                in_stock = avail > 0
        if price_cop <= 0:
            continue
        imgs = it0.get("images") or []
        img = str(imgs[0].get("imageUrl") or "") if imgs and isinstance(imgs[0], dict) else ""
        link = str(prod.get("link") or "")
        if link.startswith("/"):
            link = base_url + link
        elif not link.startswith("http"):
            link = f"{base_url}/{prod.get('linkText', '')}/p"
        offers.append({
            "store": store_label,
            "seller": seller_name,
            "channel_type": "retail",
            "title": title,
            "brand": str(prod.get("brand") or "").strip(),
            "price_cop": price_cop,
            "price_usd": round(price_cop / fx_rate, 2),
            "list_price_cop": list_cop,
            "image_url": img,
            "url": link,
            "in_stock": in_stock,
            "source_connector": connector_id,
        })
    return offers, "ok"


def _search_panamericana(query: str, fx_rate: float) -> tuple[list[dict[str, Any]], str]:
    q = urllib.parse.quote(query)
    url = f"https://www.panamericana.com.co/api/catalog_system/pub/products/search?ft={q}&_from=0&_to=9"
    _, body = fetch_url_text(url, timeout=5.0, extra_headers={"Accept": "application/json"})
    products = json.loads(body)
    if not isinstance(products, list):
        return [], "empty"
    offers: list[dict[str, Any]] = []
    for prod in products[:10]:
        title = str(prod.get("productName") or "").strip()
        items = prod.get("items") or []
        if not title or not items:
            continue
        it0 = items[0]
        sellers = it0.get("sellers") or []
        price_cop = 0
        list_cop = 0
        in_stock = True
        for sel in sellers:
            comm = sel.get("commertialOffer") or {}
            p = int(round(sanitize_price(comm.get("Price"))))
            lp = int(round(sanitize_price(comm.get("ListPrice"))))
            if p > 0 and (price_cop == 0 or p < price_cop):
                price_cop = p
                list_cop = lp if lp > p else 0
                in_stock = int(comm.get("AvailableQuantity") or 0) > 0
        if price_cop <= 0:
            continue
        imgs = it0.get("images") or []
        img = str(imgs[0].get("imageUrl") or "") if imgs and isinstance(imgs[0], dict) else ""
        link = str(prod.get("link") or f"https://www.panamericana.com.co/{prod.get('linkText', '')}/p")
        offers.append({
            "store": "Panamericana",
            "seller": "Panamericana",
            "channel_type": "retail",
            "title": title,
            "brand": str(prod.get("brand") or "").strip(),
            "price_cop": price_cop,
            "price_usd": round(price_cop / fx_rate, 2),
            "list_price_cop": list_cop,
            "image_url": img,
            "url": link,
            "in_stock": in_stock,
            "source_connector": "panamericana_vtex",
        })
    return offers, "ok"


def _search_homecenter(query: str, fx_rate: float) -> tuple[list[dict[str, Any]], str]:
    q = urllib.parse.quote(query)
    url = f"https://www.homecenter.com.co/s/search/v1/soco?q={q}&currentpage=1"
    _, body = fetch_url_text(url, timeout=5.0, extra_headers={"Accept": "application/json"})
    data = json.loads(body)
    results = data.get("data", {}).get("results") or []
    offers: list[dict[str, Any]] = []
    for item in results[:10]:
        title = str(item.get("displayName") or "").strip()
        if not title:
            continue
        prices = item.get("prices") or []
        price_cop = 0
        list_cop = 0
        for pr in prices:
            val = sanitize_price(pr.get("priceWithoutFormatting") or pr.get("price"))
            if val <= 0:
                continue
            if str(pr.get("type", "")).lower() in ("normal", "list"):
                list_cop = max(list_cop, int(round(val)))
            elif price_cop == 0 or val < price_cop:
                price_cop = int(round(val))
        if price_cop <= 0:
            continue
        prod_id = str(item.get("productId") or item.get("skuId") or "")
        link = f"https://www.homecenter.com.co/homecenter-co/product/{prod_id}" if prod_id else "https://www.homecenter.com.co"
        medias = item.get("mediaUrls") or []
        img = str(medias[0]) if medias else ""
        offers.append({
            "store": "Homecenter CO",
            "seller": str(item.get("sellerName") or "Homecenter"),
            "channel_type": "retail",
            "title": title,
            "brand": str(item.get("brand") or "").strip(),
            "price_cop": price_cop,
            "price_usd": round(price_cop / fx_rate, 2),
            "list_price_cop": list_cop if list_cop > price_cop else 0,
            "image_url": img,
            "url": link,
            "in_stock": True,
            "source_connector": "homecenter_direct",
        })
    return offers, "ok"


def _search_serper_shopping(query: str, fx_rate: float, api_key: str) -> tuple[list[dict[str, Any]], str]:
    """Conector opcional Google Shopping (Serper.dev) — se activa automáticamente con SERPER_API_KEY."""
    payload = json.dumps({"q": query, "gl": "co", "hl": "es", "num": 15}).encode("utf-8")
    req = urllib.request.Request(
        "https://google.serper.dev/shopping",
        data=payload,
        headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5.5) as resp:
        data = json.loads(resp.read().decode("utf-8", errors="ignore"))
    shopping = data.get("shopping") or []
    offers: list[dict[str, Any]] = []
    for item in shopping[:15]:
        title = str(item.get("title") or "").strip()
        raw_price = str(item.get("price") or "")
        val = sanitize_price(raw_price)
        if not title or val <= 0:
            continue
        cur = "USD" if ("US$" in raw_price or "USD" in raw_price.upper() or val < 2500) else "COP"
        price_cop = to_cop(val, cur, fx_rate)
        source_store = str(item.get("source") or "Google Shopping").strip()
        offers.append({
            "store": source_store,
            "seller": source_store,
            "channel_type": "shopping_api",
            "title": title,
            "brand": detect_brand(title),
            "price_cop": price_cop,
            "price_usd": round(price_cop / fx_rate, 2),
            "list_price_cop": 0,
            "image_url": str(item.get("imageUrl") or ""),
            "url": str(item.get("link") or ""),
            "in_stock": True,
            "source_connector": "serper_google_shopping",
        })
    return offers, "ok"


def _search_serpapi_shopping(query: str, fx_rate: float, api_key: str) -> tuple[list[dict[str, Any]], str]:
    """Conector opcional Google Shopping (SerpApi) — se activa automáticamente con SERPAPI_KEY."""
    qs = urllib.parse.urlencode({
        "engine": "google_shopping",
        "q": query,
        "gl": "co",
        "hl": "es",
        "api_key": api_key,
    })
    _, body = fetch_url_text(f"https://serpapi.com/search.json?{qs}", timeout=6.0, extra_headers={"Accept": "application/json"})
    data = json.loads(body)
    results = data.get("shopping_results") or []
    offers: list[dict[str, Any]] = []
    for item in results[:15]:
        title = str(item.get("title") or "").strip()
        val = sanitize_price(item.get("extracted_price") or item.get("price"))
        if not title or val <= 0:
            continue
        raw_p = str(item.get("price") or "")
        cur = "USD" if ("US$" in raw_p or "USD" in raw_p.upper() or val < 2500) else "COP"
        price_cop = to_cop(val, cur, fx_rate)
        source_store = str(item.get("source") or "Google Shopping").strip()
        offers.append({
            "store": source_store,
            "seller": source_store,
            "channel_type": "shopping_api",
            "title": title,
            "brand": detect_brand(title),
            "price_cop": price_cop,
            "price_usd": round(price_cop / fx_rate, 2),
            "list_price_cop": 0,
            "image_url": str(item.get("thumbnail") or ""),
            "url": str(item.get("link") or item.get("product_link") or ""),
            "in_stock": True,
            "source_connector": "serpapi_google_shopping",
        })
    return offers, "ok"


def _search_meli_api(query: str, fx_rate: float, access_token: str) -> tuple[list[dict[str, Any]], str]:
    """Conector opcional MercadoLibre API (se activa con MELI_ACCESS_TOKEN)."""
    qs = urllib.parse.urlencode({"q": query, "limit": 12})
    _, body = fetch_url_text(
        f"https://api.mercadolibre.com/sites/MCO/search?{qs}",
        timeout=5.0,
        extra_headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
    )
    data = json.loads(body)
    results = data.get("results") or []
    offers: list[dict[str, Any]] = []
    for item in results[:12]:
        title = str(item.get("title") or "").strip()
        price_cop = int(round(sanitize_price(item.get("price"))))
        if not title or price_cop <= 0:
            continue
        orig = int(round(sanitize_price(item.get("original_price"))))
        seller_nick = str((item.get("seller") or {}).get("nickname") or "Vendedor MeLi")
        offers.append({
            "store": "MercadoLibre CO",
            "seller": seller_nick,
            "channel_type": "marketplace",
            "title": title,
            "brand": detect_brand(title),
            "price_cop": price_cop,
            "price_usd": round(price_cop / fx_rate, 2),
            "list_price_cop": orig if orig > price_cop else 0,
            "image_url": str(item.get("thumbnail") or "").replace("http://", "https://"),
            "url": str(item.get("permalink") or ""),
            "in_stock": True,
            "source_connector": "meli_api",
        })
    return offers, "ok"


def discover_market_offers(query: str, fx_rate: float) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Ejecuta todos los conectores gratuitos + opcionales en paralelo y retorna ofertas + telemetría."""
    if not query.strip():
        return [], []

    serper_key = os.getenv("SERPER_API_KEY", "").strip()
    serpapi_key = os.getenv("SERPAPI_KEY", "").strip()
    meli_token = os.getenv("MELI_ACCESS_TOKEN", "").strip()

    tasks: list[tuple[str, str, Any]] = [
        ("Falabella CO", "direct_free", lambda: _search_falabella_co(query, fx_rate)),
        ("Jumbo Colombia", "direct_free", lambda: _search_vtex_intelligent("Jumbo CO", "https://www.jumbocolombia.com", "jumbo_vtex", query, fx_rate)),
        ("Olímpica", "direct_free", lambda: _search_vtex_intelligent("Olímpica", "https://www.olimpica.com", "olimpica_vtex", query, fx_rate)),
        ("Tiendas Metro CO", "direct_free", lambda: _search_vtex_intelligent("Metro CO", "https://www.tiendasmetro.co", "metro_vtex", query, fx_rate)),
        ("Panamericana", "direct_free", lambda: _search_panamericana(query, fx_rate)),
        ("Pepeganga", "direct_free", lambda: _search_vtex_intelligent("Pepeganga", "https://www.pepeganga.com", "pepeganga_vtex", query, fx_rate)),
        ("Homecenter CO", "direct_free", lambda: _search_homecenter(query, fx_rate)),
        ("Tugó CO", "direct_free", lambda: _search_vtex_intelligent("Tugó CO", "https://www.tugo.co", "tugo_vtex", query, fx_rate)),
    ]

    if serper_key:
        tasks.append(("Google Shopping (Serper)", "api_env", lambda: _search_serper_shopping(query, fx_rate, serper_key)))
    elif serpapi_key:
        tasks.append(("Google Shopping (SerpApi)", "api_env", lambda: _search_serpapi_shopping(query, fx_rate, serpapi_key)))

    if meli_token:
        tasks.append(("MercadoLibre API", "api_env", lambda: _search_meli_api(query, fx_rate, meli_token)))

    all_offers: list[dict[str, Any]] = []
    telemetry: list[dict[str, Any]] = []

    def _run_one(name: str, tier: str, fn: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        t0 = time.time()
        try:
            items, status = fn()
            return items, {
                "connector": name,
                "tier": tier,
                "status": status,
                "count": len(items),
                "latency_ms": int((time.time() - t0) * 1000),
            }
        except Exception as exc:
            return [], {
                "connector": name,
                "tier": tier,
                "status": f"error: {exc.__class__.__name__}",
                "count": 0,
                "latency_ms": int((time.time() - t0) * 1000),
            }

    with concurrent.futures.ThreadPoolExecutor(max_workers=len(tasks)) as pool:
        futs = [pool.submit(_run_one, name, tier, fn) for name, tier, fn in tasks]
        for fut in concurrent.futures.as_completed(futs, timeout=8.5):
            try:
                items, meta = fut.result()
                all_offers.extend(items)
                telemetry.append(meta)
            except Exception:
                pass

    # Informar estado de los conectores opcionales listos por variable de entorno
    if not serper_key and not serpapi_key:
        telemetry.append({
            "connector": "Google Shopping (Serper / SerpApi)",
            "tier": "api_env_ready",
            "status": "standby (configura SERPER_API_KEY o SERPAPI_KEY)",
            "count": 0,
            "latency_ms": 0,
        })
    if not meli_token:
        telemetry.append({
            "connector": "MercadoLibre API",
            "tier": "api_env_ready",
            "status": "standby (configura MELI_ACCESS_TOKEN)",
            "count": 0,
            "latency_ms": 0,
        })

    return all_offers, telemetry


# ----------------------------------------------------------------------------
# CAPA 3: HOMOLOGACIÓN (MATCHING) E INTELIGENCIA COMERCIAL / MARGEN
# ----------------------------------------------------------------------------
def _extract_tokens(text: str) -> set[str]:
    return {
        t for t in normalize_text(text).split()
        if len(t) > 1 and t not in STOPWORDS
    }


TECH_HARDWARE_TERMS = {
    "rtx", "gtx", "geforce", "radeon", "gpu", "grafica", "video", "pcie", "gddr6", "gddr7",
    "procesador", "ryzen", "intel", "motherboard", "ram", "ssd", "nvme", "audifonos",
    "celular", "smartphone", "portatil", "laptop", "monitor", "teclado", "mouse", "consola",
    "playstation", "xbox", "nintendo", "freidora", "televisor", "impresora", "parlante",
}
NON_TECH_NOISE_TERMS = {
    "regalos", "mensajes", "autoadhesiva", "novela", "libro", "libros", "cuaderno",
    "cumpleanos", "navidad", "felicitacion", "ocasion", "papeleria", "peluche", "camiseta",
    "pantalon", "zapatos", "chocolates", "galletas", "jabon", "shampoo", "detergente",
}


def score_and_filter_offers(
    source: dict[str, Any],
    raw_offers: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Calcula score estricto de homologación (0-100), bloquea falsos positivos y deduplica."""
    src_title = source.get("title") or source.get("canonical_query") or ""
    src_norm = normalize_text(src_title)
    src_query_tokens = _extract_tokens(source.get("canonical_query", ""))
    src_tokens = src_query_tokens or _extract_tokens(src_title)
    src_all_tokens = _extract_tokens(src_title) | src_query_tokens
    src_brand = normalize_text(source.get("brand", ""))
    src_price = int(source.get("price_cop") or 0)
    src_has_accessory = bool(src_all_tokens & ACCESSORY_TERMS)
    src_is_tech = bool(src_all_tokens & TECH_HARDWARE_TERMS)
    src_model_sigs = set(_extract_model_signature(src_norm))

    # Tokens clave no genéricos (excluye palabras demasiado amplias como "tarjeta" o "negro")
    generic_ambiguous = {"tarjeta", "base", "caja", "juego", "set", "kit", "pack", "combo", "mini", "pro", "max", "plus"}
    src_core_tokens = {t for t in src_tokens if t not in generic_ambiguous} or src_tokens

    seen: set[str] = set()
    scored: list[dict[str, Any]] = []

    for offer in raw_offers:
        price_cop = int(offer.get("price_cop") or 0)
        if price_cop < 10000:
            continue

        o_title = str(offer.get("title") or "")
        o_norm = normalize_text(o_title)
        o_tokens = _extract_tokens(o_title)
        o_brand = normalize_text(offer.get("brand") or detect_brand(o_title))
        o_model_sigs = set(_extract_model_signature(o_norm))

        # 1. Guardia de categoría: si el origen es hardware/tecnología, rechazar papelería/libros/regalos
        if src_is_tech and (o_tokens & NON_TECH_NOISE_TERMS):
            continue

        # 2. Guardia anti-accesorios
        if not src_has_accessory and (o_tokens & ACCESSORY_TERMS):
            if src_price > 0 and price_cop < src_price * 0.30:
                continue
            if src_price == 0 and price_cop < 45000:
                continue

        # 3. Guardia de coherencia de precio (solo si el origen tiene precio real normalizado)
        if src_price >= 20000:
            ratio = price_cop / src_price
            if ratio < 0.25 or ratio > 3.5:
                continue

        core_overlap = len(src_core_tokens & o_tokens)
        full_overlap = len(src_tokens & o_tokens)
        if core_overlap == 0 and not (src_model_sigs & o_model_sigs):
            continue

        recall = core_overlap / max(1, len(src_core_tokens))
        jaccard = full_overlap / max(1, len(src_tokens | o_tokens))

        score = int(round((recall * 56.0) + (jaccard * 18.0)))
        brand_match = bool(src_brand and (src_brand == o_brand or src_brand in o_tokens))
        brand_conflict = bool(src_brand and o_brand and src_brand != o_brand and src_brand not in o_tokens)

        model_overlap = src_model_sigs & o_model_sigs
        model_exact = bool(src_model_sigs and len(model_overlap) >= min(2, len(src_model_sigs)))
        model_partial = bool(model_overlap and not model_exact)
        model_conflict = bool(src_model_sigs and o_model_sigs and not model_overlap)

        if brand_match:
            score += 18
        elif brand_conflict:
            score -= 22

        if model_exact:
            score += 32
        elif model_partial:
            score += 14
        elif model_conflict:
            score -= 18

        score = max(0, min(99, score))

        # UMBRAL ESTRICTO: nunca mostrar coincidencias basura (< 38%)
        if score < 38:
            continue

        dedup_key = f"{offer.get('store','').lower()}::{offer.get('seller','').lower()}::{o_norm[:50]}::{price_cop}"
        if dedup_key in seen:
            continue
        seen.add(dedup_key)

        item = dict(offer)
        item["match_score"] = score
        item["match_type"] = "exact" if (score >= 72 or (model_exact and not brand_conflict)) else "similar"
        if src_price > 0:
            diff_cop = price_cop - src_price
            item["diff_vs_source_cop"] = diff_cop
            item["diff_vs_source_pct"] = round((diff_cop / src_price) * 100, 1)
        else:
            item["diff_vs_source_cop"] = 0
            item["diff_vs_source_pct"] = 0.0
        scored.append(item)

    # Ordenar: primero coincidencias exactas por precio, luego alternativas comparables por mayor match y precio
    scored.sort(key=lambda x: (0 if x.get("match_type") == "exact" else 1, -x["match_score"] if x.get("match_type") != "exact" else 0, x["price_cop"]))
    return scored[:24]


def round_psychological_cop(amount: float) -> int:
    """Redondea a precio psicológico colombiano terminado en .900 (ej. 349.900)."""
    if amount <= 0:
        return 0
    thousands = int(round(amount / 1000.0))
    if thousands <= 1:
        return int(round(amount))
    return (thousands * 1000) - 100


def compute_market_intelligence(
    source: dict[str, Any],
    offers: list[dict[str, Any]],
    fx_rate: float,
    channel: str = "mercadolibre_clasica",
    shipping_cop: int | None = None,
    ads_cpa_cop: int = 12000,
    extra_cost_cop: int = 0,
    custom_sell_price_cop: int = 0,
) -> dict[str, Any]:
    """Calcula estadísticas de mercado, veredicto Shopper y simulador de margen Seller/E-Commerce."""
    preset = CHANNEL_PRESETS.get(channel, CHANNEL_PRESETS["mercadolibre_clasica"])
    fee_pct = float(preset["fee_pct"])
    ship_cop = int(preset["default_shipping_cop"]) if shipping_cop is None else max(0, int(shipping_cop))
    ads_cop = max(0, int(ads_cpa_cop))
    extra_cop = max(0, int(extra_cost_cop))

    exact_offers = [o for o in offers if o.get("match_type") == "exact" and int(o.get("price_cop") or 0) > 0]
    pricing_pool = exact_offers if len(exact_offers) >= 2 else offers
    prices = [int(o["price_cop"]) for o in pricing_pool if int(o.get("price_cop") or 0) > 0]
    src_price = int(source.get("price_cop") or 0)

    if prices:
        min_p = min(prices)
        max_p = max(prices)
        avg_p = int(round(sum(prices) / len(prices)))
        med_p = int(round(statistics.median(prices)))
        best_offer = min(pricing_pool, key=lambda x: int(x.get("price_cop") or 10**12))
    else:
        min_p = src_price
        max_p = src_price
        avg_p = src_price
        med_p = src_price
        best_offer = None

    # ---- MODO SHOPPER ----
    savings_cop = max(0, src_price - min_p) if (src_price > 0 and min_p > 0) else 0
    savings_pct = round((savings_cop / src_price) * 100, 1) if (src_price > 0 and savings_cop > 0) else 0.0

    if src_price <= 0:
        shopper_verdict = "MERCADO_MAPEADO"
        shopper_summary = (
            f"Mejor precio detectado: ${min_p:,} COP en {best_offer['store']}."
            if best_offer
            else "Sin ofertas directas encontradas; ajusta la búsqueda o activa Shopping API."
        )
    elif savings_pct >= 12:
        shopper_verdict = "AHORRO_ALTO"
        shopper_summary = f"El link pegado está {savings_pct}% más caro. Ahorras ${savings_cop:,} COP comprando en {best_offer['store']}."
    elif savings_pct >= 3:
        shopper_verdict = "MEJOR_OPCION_DISPONIBLE"
        shopper_summary = f"Encontramos un mejor precio en {best_offer['store']} (ahorro de ${savings_cop:,} COP / {savings_pct}%)."
    else:
        shopper_verdict = "PRECIO_COMPETITIVO"
        shopper_summary = "El enlace que pegaste ya está en el rango más bajo del mercado."

    # ---- MODO SELLER / E-COMMERCE ----
    # Costo de abastecimiento: si el link pegado es proveedor/fuente más barata que el mercado, se usa como costo; si no, el menor hallado.
    if src_price > 0 and min_p > 0:
        sourcing_cost_cop = min(src_price, min_p)
    else:
        sourcing_cost_cop = src_price or min_p

    # Precio sugerido de venta en el mercado (sweet spot competitivo)
    if custom_sell_price_cop > 0:
        sell_price_cop = int(custom_sell_price_cop)
    elif med_p > 0:
        base_target = max(med_p, int(sourcing_cost_cop * 1.25)) if sourcing_cost_cop > 0 else med_p
        sell_price_cop = round_psychological_cop(min(max_p, base_target) if max_p >= med_p else base_target)
    else:
        sell_price_cop = round_psychological_cop(sourcing_cost_cop * 1.38) if sourcing_cost_cop > 0 else 0

    channel_fee_cop = int(round(sell_price_cop * (fee_pct / 100.0)))
    total_cost_cop = sourcing_cost_cop + ship_cop + ads_cop + extra_cop + channel_fee_cop
    net_profit_cop = sell_price_cop - total_cost_cop
    net_margin_pct = round((net_profit_cop / sell_price_cop) * 100, 1) if sell_price_cop > 0 else 0.0
    roi_pct = round((net_profit_cop / max(1, sourcing_cost_cop + extra_cop)) * 100, 1) if sourcing_cost_cop > 0 else 0.0
    break_even_cop = (
        int(round((sourcing_cost_cop + ship_cop + ads_cop + extra_cop) / max(0.05, 1.0 - fee_pct / 100.0)))
        if sourcing_cost_cop > 0
        else 0
    )

    # Semáforo de viabilidad comercial
    if sourcing_cost_cop <= 0 or sell_price_cop <= 0:
        seller_verdict = "SIN_DATOS_COSTO"
        seller_badge = "INGRESA COSTO"
        seller_advice = "Define el costo de compra/proveedor para calcular la rentabilidad real de venta."
    elif net_margin_pct >= 22.0 and net_profit_cop >= 20000:
        seller_verdict = "GANADOR"
        seller_badge = "OPORTUNIDAD GANADORA"
        seller_advice = f"Margen neto saludable ({net_margin_pct}%). Utilidad estimada de ${net_profit_cop:,} COP por unidad vendiendo a ${sell_price_cop:,} COP."
    elif net_margin_pct >= 10.0 and net_profit_cop > 0:
        seller_verdict = "COMPETITIVO"
        seller_badge = "MARGEN COMPETITIVO"
        seller_advice = f"Viable por volumen o bundle ({net_margin_pct}% margen). Optimiza flete o negocia costo proveedor por debajo de ${int(sourcing_cost_cop * 0.9):,} COP."
    else:
        seller_verdict = "SATURADO"
        seller_badge = "MARGEN AJUSTADO / RIESGO"
        seller_advice = f"El mercado actual presiona el margen ({net_margin_pct}%). Punto de equilibrio: ${break_even_cop:,} COP. Busca proveedor mayorista directo."

    return {
        "fx_usd_cop": fx_rate,
        "market_stats": {
            "sample_size": len(offers),
            "min_price_cop": min_p,
            "median_price_cop": med_p,
            "avg_price_cop": avg_p,
            "max_price_cop": max_p,
            "spread_pct": round(((max_p - min_p) / min_p) * 100, 1) if min_p > 0 else 0.0,
        },
        "shopper": {
            "verdict": shopper_verdict,
            "summary": shopper_summary,
            "best_offer": best_offer,
            "savings_cop": savings_cop,
            "savings_usd": round(savings_cop / fx_rate, 2),
            "savings_pct": savings_pct,
        },
        "seller": {
            "channel": channel,
            "channel_label": preset["label"],
            "channel_fee_pct": fee_pct,
            "channel_fee_cop": channel_fee_cop,
            "sourcing_cost_cop": sourcing_cost_cop,
            "shipping_cop": ship_cop,
            "ads_cpa_cop": ads_cop,
            "extra_cost_cop": extra_cop,
            "suggested_sell_price_cop": sell_price_cop,
            "suggested_sell_price_usd": round(sell_price_cop / fx_rate, 2),
            "total_cost_cop": total_cost_cop,
            "net_profit_cop": net_profit_cop,
            "net_profit_usd": round(net_profit_cop / fx_rate, 2),
            "net_margin_pct": net_margin_pct,
            "roi_pct": roi_pct,
            "break_even_cop": break_even_cop,
            "verdict": seller_verdict,
            "badge": seller_badge,
            "advice": seller_advice,
        },
        "channel_presets": CHANNEL_PRESETS,
    }


def analyze_product_opportunity(
    url: str = "",
    query_override: str = "",
    price_override_cop: int = 0,
    channel: str = "mercadolibre_clasica",
    shipping_cop: int | None = None,
    ads_cpa_cop: int = 12000,
    extra_cost_cop: int = 0,
    custom_sell_price_cop: int = 0,
) -> dict[str, Any]:
    """Pipeline maestro ARES 2.0: 1 Link (o búsqueda) -> Extracción -> Mercado -> Decisión."""
    t0 = time.time()
    trm = get_trm_info()
    fx_rate = float(trm["rate"])

    source = extract_source_product(
        target_url=url,
        fx_rate=fx_rate,
        override_title=query_override,
        override_price_cop=price_override_cop,
    )

    search_query = source.get("canonical_query") or query_override.strip()
    raw_offers, telemetry = discover_market_offers(search_query, fx_rate)
    offers = score_and_filter_offers(source, raw_offers)

    # Si hubo pocas ofertas homologadas (< 4), ampliar preservando firma de modelo (ej. "tarjeta grafica rtx" o "rtx 5060")
    if len(offers) < 4 and len(search_query.split()) > 2:
        sigs = _extract_model_signature(normalize_text(source.get("title", "")))
        if len(sigs) >= 2:
            broader_query = " ".join(sigs[:2])
        else:
            broader_query = " ".join(search_query.split()[:3])
        if broader_query and broader_query != search_query:
            extra_offers, extra_tel = discover_market_offers(broader_query, fx_rate)
            if extra_offers:
                raw_offers.extend(extra_offers)
                offers = score_and_filter_offers(source, raw_offers)
                by_name = {t["connector"]: t for t in telemetry}
                for et in extra_tel:
                    name = et["connector"]
                    if name in by_name:
                        by_name[name]["count"] = max(by_name[name].get("count", 0), et.get("count", 0))
                        if et.get("status") == "ok":
                            by_name[name]["status"] = "ok"
                    else:
                        telemetry.append(et)

    # Si la página origen (o búsqueda por nombre) no trajo imagen, heredar la foto de la mejor oferta homologada
    if not source.get("image_url") and offers:
        for cand in offers:
            if cand.get("image_url"):
                source["image_url"] = cand["image_url"]
                break

    intelligence = compute_market_intelligence(
        source=source,
        offers=offers,
        fx_rate=fx_rate,
        channel=channel,
        shipping_cop=shipping_cop,
        ads_cpa_cop=ads_cpa_cop,
        extra_cost_cop=extra_cost_cop,
        custom_sell_price_cop=custom_sell_price_cop,
    )
    intelligence["trm_date"] = trm["date"]
    intelligence["trm_source"] = trm["source"]

    return {
        "status": "success",
        "engine": "NOVUX ARES 2.0 // Market & Arbitrage Engine",
        "duration_sec": round(time.time() - t0, 2),
        "source_product": source,
        "market_offers": offers,
        "intelligence": intelligence,
        "connectors_telemetry": telemetry,
    }
