import csv
import io
import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import unquote

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

DB_PATH = "/tmp/sentinel_telemetry.db"
KV_URL = os.environ.get("KV_REST_API_URL") or os.environ.get("UPSTASH_REDIS_REST_URL")
KV_TOKEN = os.environ.get("KV_REST_API_TOKEN") or os.environ.get("UPSTASH_REDIS_REST_TOKEN")
USE_KV = bool(KV_URL and KV_TOKEN)

app = FastAPI(title="SentinelTrace Vercel API", version="2.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def init_sqlite():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS visits (
                id TEXT PRIMARY KEY, timestamp TEXT NOT NULL, ip TEXT NOT NULL,
                city TEXT, region TEXT, country TEXT, country_code TEXT, isp TEXT,
                lat REAL, lon REAL, device_id TEXT NOT NULL, persistent_id TEXT,
                os TEXT, browser TEXT, device_type TEXT, screen TEXT, cores TEXT,
                memory TEXT, timezone TEXT, language TEXT, network TEXT,
                webgl_renderer TEXT, canvas_hash TEXT, page TEXT, referrer TEXT,
                user_agent TEXT, risk_score INTEGER DEFAULT 0,
                risk_level TEXT DEFAULT 'low', flags TEXT DEFAULT '[]'
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS blocklist (
                id TEXT PRIMARY KEY, type TEXT NOT NULL, value TEXT NOT NULL UNIQUE, added_at TEXT NOT NULL
            )
            """
        )


if not USE_KV:
    init_sqlite()


async def kv_cmd(*args):
    async with httpx.AsyncClient(timeout=4.0) as client:
        r = await client.post(
            KV_URL,
            headers={"Authorization": f"Bearer {KV_TOKEN}"},
            json=list(args),
        )
        r.raise_for_status()
        return r.json().get("result")


class TelemetryPayload(BaseModel):
    deviceId: str
    persistentId: Optional[str] = None
    os: Optional[str] = "Unknown"
    browser: Optional[str] = "Unknown"
    deviceType: Optional[str] = "Desktop"
    screen: Optional[str] = None
    cores: Optional[str] = None
    memory: Optional[str] = None
    timezone: Optional[str] = None
    language: Optional[str] = None
    network: Optional[str] = None
    webglRenderer: Optional[str] = None
    canvasHash: Optional[str] = None
    page: Optional[str] = "/"
    referrer: Optional[str] = "Direct"


class BlockRulePayload(BaseModel):
    type: str
    value: str


def extract_client_ip(request: Request) -> str:
    for header in ("x-vercel-forwarded-for", "x-forwarded-for", "x-real-ip", "cf-connecting-ip"):
        val = request.headers.get(header)
        if val:
            return val.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"


async def resolve_geo(request: Request, ip: str) -> dict:
    # 1. Instant Vercel Edge Geo Headers
    v_city = request.headers.get("x-vercel-ip-city")
    v_country = request.headers.get("x-vercel-ip-country")
    v_region = request.headers.get("x-vercel-ip-country-region")
    v_lat = request.headers.get("x-vercel-ip-latitude")
    v_lon = request.headers.get("x-vercel-ip-longitude")

    geo = {
        "city": unquote(v_city) if v_city else "Unknown",
        "region": unquote(v_region) if v_region else "",
        "country": v_country or "Unknown",
        "countryCode": v_country or "XX",
        "isp": "Vercel Edge Network",
        "lat": float(v_lat) if v_lat else None,
        "lon": float(v_lon) if v_lon else None,
    }

    # 2. Enrich ISP/ASN & full country name via ipapi.co
    if ip not in ("127.0.0.1", "::1") and not ip.startswith(("10.", "192.168.")):
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                r = await client.get(f"https://ipapi.co/{ip}/json/")
                if r.status_code == 200:
                    d = r.json()
                    if not d.get("error"):
                        geo["isp"] = d.get("org") or geo["isp"]
                        geo["country"] = d.get("country_name") or geo["country"]
                        if geo["city"] == "Unknown":
                            geo["city"] = d.get("city", "Unknown")
                            geo["region"] = d.get("region", "")
                            geo["countryCode"] = d.get("country_code", "XX")
                            geo["lat"] = d.get("latitude")
                            geo["lon"] = d.get("longitude")
        except Exception:
            pass
    return geo


async def get_all_blocklist() -> list:
    if USE_KV:
        raw = await kv_cmd("GET", "sentinel:blocklist")
        return json.loads(raw) if raw else []
    init_sqlite()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT id, type, value, added_at AS addedAt FROM blocklist ORDER BY added_at DESC").fetchall()
        return [dict(r) for r in rows]


@app.get("/api/health")
def health():
    return {"status": "ok", "storage": "upstash-kv" if USE_KV else "tmp-sqlite"}


@app.post("/api/collect")
async def collect_visit(payload: TelemetryPayload, request: Request):
    ip = extract_client_ip(request)
    ua = request.headers.get("user-agent", "Unknown")
    geo = await resolve_geo(request, ip)
    now = datetime.now(timezone.utc).isoformat()
    visit_id = f"vis_{int(datetime.now().timestamp() * 1000)}_{os.urandom(2).hex()}"

    flags = ["Vercel Edge"]
    risk_score = 10
    if "headless" in (payload.webglRenderer or "").lower() or "bot" in ua.lower():
        flags.append("Automated / Headless")
        risk_score += 55
    if any(k in (geo["isp"] or "").lower() for k in ("vpn", "tor", "hosting", "datacenter", "m247")):
        flags.append("VPN / Datacenter ASN")
        risk_score += 40

    rules = await get_all_blocklist()
    if any((r["type"] == "ip" and r["value"] == ip) or (r["type"] == "device" and r["value"] == payload.deviceId) for r in rules):
        flags.append("Blocklist Match")
        risk_score = 98

    risk_level = "high" if risk_score >= 70 else "medium" if risk_score >= 40 else "low"
    record = {
        "id": visit_id, "timestamp": now, "ip": ip, **geo,
        "deviceId": payload.deviceId, "persistentId": payload.persistentId,
        "os": payload.os, "browser": payload.browser, "deviceType": payload.deviceType,
        "screen": payload.screen, "cores": payload.cores, "memory": payload.memory,
        "timezone": payload.timezone, "language": payload.language, "network": payload.network,
        "webglRenderer": payload.webglRenderer, "canvasHash": payload.canvasHash,
        "page": payload.page, "referrer": payload.referrer, "userAgent": ua,
        "riskScore": risk_score, "riskLevel": risk_level, "flags": flags,
    }

    if USE_KV:
        await kv_cmd("LPUSH", "sentinel:visits", json.dumps(record))
        await kv_cmd("LTRIM", "sentinel:visits", 0, 499)
    else:
        init_sqlite()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute(
                "INSERT INTO visits VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    visit_id, now, ip, geo["city"], geo["region"], geo["country"], geo["countryCode"],
                    geo["isp"], geo["lat"], geo["lon"], payload.deviceId, payload.persistentId,
                    payload.os, payload.browser, payload.deviceType, payload.screen,
                    str(payload.cores), str(payload.memory), payload.timezone, payload.language,
                    payload.network, payload.webglRenderer, payload.canvasHash, payload.page,
                    payload.referrer, ua, risk_score, risk_level, json.dumps(flags),
                ),
            )
    return {"status": "recorded", "id": visit_id, "ip": ip, "city": geo["city"], "countryCode": geo["countryCode"], "riskLevel": risk_level}


@app.get("/api/visits")
async def list_visits(limit: int = 250):
    if USE_KV:
        items = await kv_cmd("LRANGE", "sentinel:visits", 0, limit - 1)
        return [json.loads(i) for i in (items or [])]
    init_sqlite()
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM visits ORDER BY timestamp DESC LIMIT ?", (limit,)).fetchall()
        return [
            {
                "id": r["id"], "timestamp": r["timestamp"], "ip": r["ip"], "city": r["city"],
                "region": r["region"], "country": r["country"], "countryCode": r["country_code"],
                "isp": r["isp"], "lat": r["lat"], "lon": r["lon"], "deviceId": r["device_id"],
                "persistentId": r["persistent_id"], "os": r["os"], "browser": r["browser"],
                "deviceType": r["device_type"], "screen": r["screen"], "cores": r["cores"],
                "memory": r["memory"], "timezone": r["timezone"], "language": r["language"],
                "network": r["network"], "webglRenderer": r["webgl_renderer"],
                "canvasHash": r["canvas_hash"], "page": r["page"], "referrer": r["referrer"],
                "userAgent": r["user_agent"], "riskScore": r["risk_score"],
                "riskLevel": r["risk_level"], "flags": json.loads(r["flags"] or "[]"),
            }
            for r in rows
        ]


@app.delete("/api/visits")
async def clear_visits():
    if USE_KV:
        await kv_cmd("DEL", "sentinel:visits")
    else:
        init_sqlite()
        with sqlite3.connect(DB_PATH) as conn:
            conn.execute("DELETE FROM visits")
    return {"status": "cleared"}


@app.get("/api/blocklist")
async def get_blocklist():
    return await get_all_blocklist()


@app.post("/api/blocklist")
async def add_blocklist(rule: BlockRulePayload):
    if rule.type not in ("ip", "device"):
        raise HTTPException(status_code=400, detail="type must be 'ip' or 'device'")
    new_rule = {"id": f"blk_{int(datetime.now().timestamp() * 1000)}", "type": rule.type, "value": rule.value.strip(), "addedAt": datetime.now(timezone.utc).isoformat()}
    if USE_KV:
        rules = await get_all_blocklist()
        if any(r["value"] == new_rule["value"] for r in rules):
            raise HTTPException(status_code=409, detail="Rule already exists")
        rules.insert(0, new_rule)
        await kv_cmd("SET", "sentinel:blocklist", json.dumps(rules))
        return new_rule
    init_sqlite()
    with sqlite3.connect(DB_PATH) as conn:
        try:
            conn.execute("INSERT INTO blocklist VALUES (?, ?, ?, ?)", (new_rule["id"], new_rule["type"], new_rule["value"], new_rule["addedAt"]))
        except sqlite3.IntegrityError:
            raise HTTPException(status_code=409, detail="Rule already exists")
    return new_rule


@app.delete("/api/blocklist/{rule_id}")
async def delete_blocklist(rule_id: str):
    if USE_KV:
        rules = [r for r in await get_all_blocklist() if r["id"] != rule_id]
        await kv_cmd("SET", "sentinel:blocklist", json.dumps(rules))
        return {"status": "deleted"}
    init_sqlite()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM blocklist WHERE id = ?", (rule_id,))
    return {"status": "deleted"}


@app.get("/api/export.csv")
async def export_csv():
    rows = await list_visits(limit=500)
    output = io.StringIO()
    if rows:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        for r in rows:
            writer.writerow(r)
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=sentineltrace-visits.csv"})
