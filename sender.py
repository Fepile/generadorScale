"""
sender.py — formata e envia sinais para todos os bots/grupos ativos.
"""
import httpx
import asyncio
from database import get_active_bots, get_settings, mark_sent


# ── Formatação ────────────────────────────────

def build_message(sig: dict, settings: dict) -> str:
    direction_line = "🔼 *COMPRA (CALL)*" if sig["direction"].upper() in ("BUY","CALL") else "🔽 *VENDA (PUT)*"
    utc_str = f"UTC{'+' if sig['utc_offset'] >= 0 else ''}{sig['utc_offset']}"

    mg_lines = []
    for i in range(1, int(sig["martingale"]) + 1):
        mg_lines.append(f"  G{i}: `——`")

    mg_block = "\n".join(mg_lines) if mg_lines else "  _Sem martingale_"

    lines = [
        f"{settings.get('signal_prefix', '📊 SINAL')}",
        f"",
        f"*Ativo:* `{sig['asset'].upper()}`",
        f"*Direção:* {direction_line}",
        f"*Horário:* `{sig['entry_time']}` \\({utc_str}\\)",
        f"*Expiração:* `{sig['expiry_min']} minuto{'s' if int(sig['expiry_min']) > 1 else ''}`",
        f"",
        f"*Martingale:*",
        mg_block,
        f"",
        f"⏳ _Aguardando entrada\\.\\.\\._",
    ]
    return "\n".join(lines)


def build_result_message(sig: dict, entry_num: int, result: str, settings: dict) -> str:
    emoji = settings.get('win_emoji', '✅') if result == 'win' else settings.get('loss_emoji', '❌')
    label = "WIN" if result == 'win' else "LOSS"
    entry_label = "Entrada" if entry_num == 1 else f"G{entry_num - 1}"
    return (
        f"{emoji} *{label}* \\— Sinal \\#{sig['id']}\n"
        f"*{entry_label}:* `{sig['asset'].upper()}` {sig['direction'].upper()}\n"
    )


# ── Envio ─────────────────────────────────────

async def _send_one(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat_id,
        "text": text,
        "parse_mode": "MarkdownV2",
        "disable_web_page_preview": True,
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            r = await client.post(url, json=payload)
            return r.status_code == 200
    except Exception as e:
        print(f"[sender] Erro ao enviar para {chat_id}: {e}")
        return False


async def broadcast_signal(sig: dict) -> dict:
    """Envia o sinal para todos os bots ativos. Retorna resumo."""
    bots    = get_active_bots()
    settings = get_settings()
    text     = build_message(sig, settings)

    results = await asyncio.gather(*[
        _send_one(b["token"], b["chat_id"], text) for b in bots
    ])

    ok  = sum(results)
    err = len(results) - ok

    if ok > 0:
        mark_sent(sig["id"])

    print(f"[sender] Sinal #{sig['id']} → {ok} ok / {err} erro(s)")
    return {"sent": ok, "errors": err, "total_bots": len(bots)}


async def broadcast_result(sig: dict, entry_num: int, result: str) -> dict:
    bots     = get_active_bots()
    settings = get_settings()
    text     = build_result_message(sig, entry_num, result, settings)

    results = await asyncio.gather(*[
        _send_one(b["token"], b["chat_id"], text) for b in bots
    ])
    ok = sum(results)
    return {"sent": ok, "total_bots": len(bots)}


async def test_bot(token: str, chat_id: str) -> bool:
    """Envia mensagem de teste para verificar se o bot está configurado."""
    return await _send_one(token, chat_id,
        "✅ Bot conectado com sucesso ao painel de sinais\\!")
