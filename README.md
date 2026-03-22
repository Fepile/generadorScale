# 📊 SignalDesk — Painel de Sinais de Opções Binárias

Painel web completo para geração e gestão de sinais de opções binárias,
com integração ao TradingView (webhook), análise técnica interna (RSI + EMA)
e broadcast para múltiplos bots/grupos do Telegram.

---

## 🚀 Instalação

```bash
cd binary_signals

python -m venv venv
source venv/bin/activate       # Linux/Mac
venv\Scripts\activate          # Windows

pip install -r requirements.txt

cp .env.example .env
# edite o .env com suas configurações

cd backend
python main.py
```

Acesse: **http://localhost:8000**
Login padrão: `admin` / `admin123`

---

## 🗺️ Funcionalidades do Painel

### Dashboard
- Estatísticas gerais: total de sinais, win rate, wins e losses
- Lista dos últimos sinais com botões de resultado

### Novo Sinal (manual)
- Seleciona ativo (EUR/USD, GBP/USD, etc.)
- Direção: CALL ou PUT
- Horário de entrada + UTC
- Tempo de expiração (configurável por sinal)
- Número de entradas de martingale (0 a 5)
- Preview em tempo real da mensagem
- Envia para TODOS os bots ativos simultaneamente

### Sinais
- Histórico completo
- Botões de resultado inline: Win / Loss por entrada (G1, G2, G3...)
- Status: pending → sent → win/loss/closed

### Analisar (RSI + EMA)
- Análise técnica de qualquer par Binance
- RSI(14), EMA9/EMA21, padrão de engulf
- Score de confluência em %
- Scan automático de múltiplos pares
- Botão "Usar este sinal" preenche o formulário

### Bots Telegram
- Cadastro ilimitado de bots (token + chat ID)
- Ativar/desativar individualmente
- Testar conexão com um clique
- Todos os sinais são enviados em broadcast para os ativos

### Configurações
- Martingale padrão
- Expiração padrão
- Prefixo da mensagem
- Emojis de win/loss

---

## 🔗 TradingView Webhook

### URL:
```
https://SEU_DOMINIO/webhook/tradingview?secret=SEU_WEBHOOK_SECRET
```

### Corpo do Alert (JSON):
```json
{
  "asset":      "{{ticker}}",
  "direction":  "CALL",
  "entry_time": "{{time}}",
  "expiry_min": 5,
  "utc_offset": -3,
  "martingale": 2,
  "strategy":   "RSI + EMA"
}
```

> Para CALL e PUT no mesmo ativo, crie dois alerts diferentes alterando `"direction"`.

---

## 💬 Formato da mensagem no Telegram

```
📊 SINAL DE OPÇÕES BINÁRIAS

Ativo: EUR/USD
Direção: 🔼 COMPRA (CALL)
Horário: 14:30 (UTC-3)
Expiração: 5 minutos

Martingale:
  G1: ——
  G2: ——

⏳ Aguardando entrada...
```

---

## ☁️ Deploy

### Railway (mais fácil)
1. Suba o projeto no GitHub
2. Conecte no [railway.app](https://railway.app)
3. Configure as variáveis de ambiente
4. Domínio HTTPS gerado automaticamente ✅

### VPS com nginx
```nginx
server {
    listen 443 ssl;
    server_name seudominio.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
    }
}
```

```bash
sudo systemctl start signals-panel
```

---

## 📁 Estrutura

```
binary_signals/
├── backend/
│   ├── main.py        # FastAPI + todas as rotas
│   ├── database.py    # SQLite
│   ├── sender.py      # Broadcast Telegram
│   ├── analyzer.py    # RSI + EMA + scan
│   └── config.py
├── frontend/
│   └── templates/
│       └── index.html # SPA completo
├── requirements.txt
└── .env.example
```
