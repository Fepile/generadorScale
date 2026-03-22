import os
from dotenv import load_dotenv
load_dotenv()

SECRET_KEY       = os.getenv("SECRET_KEY", "troca_esta_chave_em_producao_2024")
ADMIN_USER       = os.getenv("ADMIN_USER", "admin")
ADMIN_PASS       = os.getenv("ADMIN_PASS", "admin123")
DATABASE_URL     = os.getenv("DATABASE_URL", "signals.db")
WEBHOOK_SECRET   = os.getenv("WEBHOOK_SECRET", "webhook_secret_123")
PORT             = int(os.getenv("PORT", 8000))
