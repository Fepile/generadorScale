"""
analyzer.py — lógica interna de análise para geração automática de sinais.
Usa RSI, médias móveis (EMA 9/21) e candle pattern como filtros de confluência.
Dados via API pública da Binance (sem autenticação).
"""
import httpx
import asyncio
from datetime import datetime, timezone


FOREX_PAIRS = {
    "EUR/USD": "EURUSDT",
    "GBP/USD": "GBPUSDT",
    "USD/JPY": "USDTJPY",
    "AUD/USD": "AUDUSD",
    "USD/CHF": "USDCHF",
}

# Para forex, usa Twelve Data (gratuito) quando Binance não tiver o par
TWELVE_DATA_KEY = ""   # opcional — deixe vazio para usar só crypto/stables


async def fetch_klines(symbol: str, interval: str = "5m", limit: int = 50) -> list:
    """Busca candles da Binance."""
    url = "https://api.binance.com/api/v3/klines"
    params = {"symbol": symbol, "interval": interval, "limit": limit}
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.get(url, params=params)
            r.raise_for_status()
            return r.json()
    except Exception as e:
        print(f"[analyzer] Klines error {symbol}: {e}")
        return []


def calc_rsi(closes: list, period: int = 14) -> float:
    if len(closes) < period + 1:
        return 50.0
    gains, losses = [], []
    for i in range(1, period + 1):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0))
        losses.append(max(-diff, 0))
    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


def calc_ema(closes: list, period: int) -> float:
    if len(closes) < period:
        return closes[-1]
    k = 2 / (period + 1)
    ema = sum(closes[:period]) / period
    for price in closes[period:]:
        ema = price * k + ema * (1 - k)
    return round(ema, 6)


def candle_pattern(candles: list) -> str | None:
    """Identifica padrão de reversão simples no último candle."""
    if len(candles) < 2:
        return None
    last  = candles[-1]
    prev  = candles[-2]
    o, h, l, c = float(last[1]), float(last[2]), float(last[3]), float(last[4])
    body  = abs(c - o)
    total = h - l
    if total == 0:
        return None
    # Doji — indecisão
    if body / total < 0.1:
        return None
    # Engulf de alta
    if c > o and float(prev[4]) < float(prev[1]) and c > float(prev[1]) and o < float(prev[4]):
        return "call"
    # Engulf de baixa
    if c < o and float(prev[4]) > float(prev[1]) and c < float(prev[1]) and o > float(prev[4]):
        return "put"
    return None


async def analyze(symbol_binance: str, interval: str = "5m") -> dict | None:
    """
    Retorna {'direction': 'CALL'|'PUT', 'confidence': float, 'reasons': [str]}
    ou None se não houver sinal.
    """
    klines = await fetch_klines(symbol_binance, interval, limit=60)
    if len(klines) < 30:
        return None

    closes = [float(k[4]) for k in klines]
    rsi    = calc_rsi(closes)
    ema9   = calc_ema(closes, 9)
    ema21  = calc_ema(closes, 21)
    pattern = candle_pattern(klines)
    price  = closes[-1]

    score_call = 0
    score_put  = 0
    reasons    = []

    # RSI
    if rsi < 30:
        score_call += 2
        reasons.append(f"RSI sobrevendido ({rsi})")
    elif rsi > 70:
        score_put += 2
        reasons.append(f"RSI sobrecomprado ({rsi})")
    elif rsi < 45:
        score_call += 1
        reasons.append(f"RSI abaixo de 45 ({rsi})")
    elif rsi > 55:
        score_put += 1
        reasons.append(f"RSI acima de 55 ({rsi})")

    # Cruzamento EMA
    if ema9 > ema21 and price > ema9:
        score_call += 2
        reasons.append("EMA9 acima de EMA21 (tendência alta)")
    elif ema9 < ema21 and price < ema9:
        score_put += 2
        reasons.append("EMA9 abaixo de EMA21 (tendência baixa)")

    # Padrão de candle
    if pattern == "call":
        score_call += 2
        reasons.append("Engulf de alta detectado")
    elif pattern == "put":
        score_put += 2
        reasons.append("Engulf de baixa detectado")

    total = score_call + score_put
    if total == 0 or max(score_call, score_put) < 3:
        return None  # sem confluência suficiente

    direction  = "CALL" if score_call > score_put else "PUT"
    confidence = round(max(score_call, score_put) / total * 100, 1)

    return {
        "direction":  direction,
        "confidence": confidence,
        "reasons":    reasons,
        "rsi":        rsi,
        "ema9":       ema9,
        "ema21":      ema21,
        "price":      price,
    }


async def scan_all(interval: str = "5m") -> list:
    """Escaneia todos os pares suportados e retorna sinais com confluência."""
    pairs = [
        ("EUR/USD",  "EURUSDT"),
        ("BTC/USD",  "BTCUSDT"),
        ("ETH/USD",  "ETHUSDT"),
        ("GBP/USD",  "BTCUSDT"),   # placeholder — troque por feed real
    ]
    signals = []
    for label, symbol in pairs:
        result = await analyze(symbol, interval)
        if result:
            signals.append({"asset": label, **result})
    return signals
