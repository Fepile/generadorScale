"""
main.py — FastAPI backend do painel de sinais de opções binárias.

Rotas:
  POST /api/auth/login
  GET  /api/bots
  POST /api/bots
  DELETE /api/bots/{id}
  POST /api/bots/{id}/toggle
  POST /api/bots/{id}/test
  GET  /api/signals
  POST /api/signals
  POST /api/signals/{id}/result
  GET  /api/stats
  GET  /api/settings
  POST /api/settings
  POST /webhook/tradingview
  POST /api/analyze          ← análise interna (RSI/EMA)
"""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone, timedelta

import jwt
import uvicorn
from fastapi import FastAPI, HTTPException, Depends, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from config import SECRET_KEY, ADMIN_USER, ADMIN_PASS, WEBHOOK_SECRET, PORT
from database import (
    init_db, list_bots, add_bot, toggle_bot, delete_bot,
    insert_signal, mark_sent, set_signal_result,
    list_signals, get_signal, get_signal_results,
    get_stats, get_settings, save_settings
)
from sender import broadcast_signal, broadcast_result, test_bot
from analyzer import scan_all, analyze


# ── Auth helpers ──────────────────────────────

def create_token(user: str) -> str:
    payload = {"sub": user, "exp": datetime.now(timezone.utc) + timedelta(hours=12)}
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")

def verify_token(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Token ausente")
    token = auth.split(" ", 1)[1]
    try:
        data = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        return data["sub"]
    except Exception:
        raise HTTPException(401, "Token inválido")


# ── Pydantic models ───────────────────────────

class LoginIn(BaseModel):
    username: str
    password: str

class BotIn(BaseModel):
    name:    str
    token:   str
    chat_id: str

class SignalIn(BaseModel):
    asset:       str
    direction:   str
    entry_time:  str
    expiry_min:  int   = 5
    utc_offset:  int   = 0
    martingale:  int   = 2
    strategy:    str | None = None
    source:      str   = "manual"

class ResultIn(BaseModel):
    entry_num: int  = 1
    result:    str            # win | loss

class SettingsIn(BaseModel):
    data: dict

class AnalyzeIn(BaseModel):
    symbol:   str = "BTCUSDT"
    interval: str = "5m"


# ── Lifespan ──────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    print("✅ DB inicializado")
    yield

app = FastAPI(title="Binary Signals Panel", lifespan=lifespan)

app.add_middleware(CORSMiddleware,
    allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# serve static files
import os, pathlib
static_dir = pathlib.Path(__file__).parent.parent / "frontend" / "static"
templates_dir = pathlib.Path(__file__).parent.parent / "frontend" / "templates"
if static_dir.exists():
    app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")


# ── Auth ──────────────────────────────────────

@app.post("/api/auth/login")
async def login(body: LoginIn):
    if body.username != ADMIN_USER or body.password != ADMIN_PASS:
        raise HTTPException(401, "Credenciais inválidas")
    return {"token": create_token(body.username), "user": body.username}


# ── Bots ──────────────────────────────────────

@app.get("/api/bots")
async def api_list_bots(user=Depends(verify_token)):
    return list_bots()

@app.post("/api/bots")
async def api_add_bot(body: BotIn, user=Depends(verify_token)):
    add_bot(body.name, body.token, body.chat_id)
    return {"ok": True}

@app.delete("/api/bots/{bot_id}")
async def api_delete_bot(bot_id: int, user=Depends(verify_token)):
    delete_bot(bot_id)
    return {"ok": True}

@app.post("/api/bots/{bot_id}/toggle")
async def api_toggle_bot(bot_id: int, request: Request, user=Depends(verify_token)):
    body = await request.json()
    toggle_bot(bot_id, 1 if body.get("active") else 0)
    return {"ok": True}

@app.post("/api/bots/{bot_id}/test")
async def api_test_bot(bot_id: int, user=Depends(verify_token)):
    bots = list_bots()
    bot  = next((b for b in bots if b["id"] == bot_id), None)
    if not bot:
        raise HTTPException(404, "Bot não encontrado")
    ok = await test_bot(bot["token"], bot["chat_id"])
    return {"ok": ok}


# ── Signals ───────────────────────────────────

@app.get("/api/signals")
async def api_list_signals(user=Depends(verify_token)):
    return list_signals(100)

@app.post("/api/signals")
async def api_create_signal(body: SignalIn, user=Depends(verify_token)):
    sig = body.model_dump()
    signal_id = insert_signal(sig)
    sig["id"] = signal_id
    result = await broadcast_signal(sig)
    return {"signal_id": signal_id, "broadcast": result}

@app.post("/api/signals/{signal_id}/result")
async def api_signal_result(signal_id: int, body: ResultIn, user=Depends(verify_token)):
    sig = get_signal(signal_id)
    if not sig:
        raise HTTPException(404, "Sinal não encontrado")
    set_signal_result(signal_id, body.result, body.entry_num)
    broadcast_res = await broadcast_result(sig, body.entry_num, body.result)
    return {"ok": True, "broadcast": broadcast_res}

@app.get("/api/signals/{signal_id}/results")
async def api_get_results(signal_id: int, user=Depends(verify_token)):
    return get_signal_results(signal_id)


# ── Stats ─────────────────────────────────────

@app.get("/api/stats")
async def api_stats(user=Depends(verify_token)):
    return get_stats()


# ── Settings ──────────────────────────────────

@app.get("/api/settings")
async def api_get_settings(user=Depends(verify_token)):
    return get_settings()

@app.post("/api/settings")
async def api_save_settings(body: SettingsIn, user=Depends(verify_token)):
    save_settings(body.data)
    return {"ok": True}


# ── Analyzer ─────────────────────────────────

@app.post("/api/analyze")
async def api_analyze(body: AnalyzeIn, user=Depends(verify_token)):
    result = await analyze(body.symbol, body.interval)
    return result or {"direction": None, "message": "Sem confluência no momento"}

@app.get("/api/scan")
async def api_scan(user=Depends(verify_token)):
    results = await scan_all()
    return results


# ── TradingView Webhook ───────────────────────

class TVAlert(BaseModel):
    asset:       str
    direction:   str
    entry_time:  str | None = None
    expiry_min:  int        = 5
    utc_offset:  int        = 0
    martingale:  int        = 2
    strategy:    str | None = None

@app.post("/webhook/tradingview")
async def tradingview_webhook(alert: TVAlert, request: Request):
    secret = request.query_params.get("secret", "")
    if secret != WEBHOOK_SECRET:
        raise HTTPException(401, "Unauthorized")

    now_utc = datetime.now(timezone.utc).strftime("%H:%M")
    sig = alert.model_dump()
    sig["entry_time"] = sig["entry_time"] or now_utc
    sig["source"] = "tradingview"

    signal_id = insert_signal(sig)
    sig["id"]  = signal_id
    result = await broadcast_signal(sig)
    return {"ok": True, "signal_id": signal_id, "broadcast": result}


# ── SPA fallback ──────────────────────────────

@app.get("/{full_path:path}")
async def spa(full_path: str):
    index = templates_dir / "index.html"
    if index.exists():
        return FileResponse(str(index))
    return JSONResponse({"message": "Binary Signals API", "version": "1.0"})


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=PORT, reload=True)
