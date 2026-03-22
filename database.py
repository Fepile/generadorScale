import sqlite3
from datetime import datetime
from config import DATABASE_URL


def get_conn():
    conn = sqlite3.connect(DATABASE_URL)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    conn = get_conn()
    conn.executescript("""
        CREATE TABLE IF NOT EXISTS bots (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            name        TEXT NOT NULL,
            token       TEXT NOT NULL UNIQUE,
            chat_id     TEXT NOT NULL,
            active      INTEGER DEFAULT 1,
            created_at  TEXT DEFAULT (datetime('now'))
        );

        CREATE TABLE IF NOT EXISTS signals (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            asset         TEXT NOT NULL,
            direction     TEXT NOT NULL,
            entry_time    TEXT NOT NULL,
            expiry_min    INTEGER NOT NULL DEFAULT 5,
            utc_offset    INTEGER NOT NULL DEFAULT 0,
            martingale    INTEGER NOT NULL DEFAULT 2,
            strategy      TEXT,
            source        TEXT DEFAULT 'manual',
            status        TEXT DEFAULT 'pending',
            result        TEXT,
            created_at    TEXT DEFAULT (datetime('now')),
            sent_at       TEXT
        );

        CREATE TABLE IF NOT EXISTS signal_results (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            signal_id   INTEGER NOT NULL,
            entry_num   INTEGER NOT NULL DEFAULT 1,
            result      TEXT NOT NULL,
            recorded_at TEXT DEFAULT (datetime('now')),
            FOREIGN KEY (signal_id) REFERENCES signals(id)
        );

        CREATE TABLE IF NOT EXISTS settings (
            key   TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );

        INSERT OR IGNORE INTO settings (key, value) VALUES
            ('martingale_default', '2'),
            ('expiry_default',     '5'),
            ('utc_default',        '0'),
            ('signal_prefix',      '📊 SINAL DE OPÇÕES BINÁRIAS'),
            ('win_emoji',          '✅'),
            ('loss_emoji',         '❌'),
            ('auto_result',        '0');
    """)
    conn.commit()
    conn.close()


# ── Bots ──────────────────────────────────────

def list_bots():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM bots ORDER BY id").fetchall()
    conn.close()
    return [dict(r) for r in rows]

def add_bot(name, token, chat_id):
    conn = get_conn()
    conn.execute("INSERT INTO bots (name, token, chat_id) VALUES (?,?,?)", (name, token, chat_id))
    conn.commit()
    conn.close()

def toggle_bot(bot_id, active):
    conn = get_conn()
    conn.execute("UPDATE bots SET active=? WHERE id=?", (active, bot_id))
    conn.commit()
    conn.close()

def delete_bot(bot_id):
    conn = get_conn()
    conn.execute("DELETE FROM bots WHERE id=?", (bot_id,))
    conn.commit()
    conn.close()

def get_active_bots():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM bots WHERE active=1").fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ── Signals ───────────────────────────────────

def insert_signal(data: dict) -> int:
    conn = get_conn()
    c = conn.execute("""
        INSERT INTO signals (asset, direction, entry_time, expiry_min, utc_offset, martingale, strategy, source)
        VALUES (:asset, :direction, :entry_time, :expiry_min, :utc_offset, :martingale, :strategy, :source)
    """, data)
    sid = c.lastrowid
    conn.commit()
    conn.close()
    return sid

def mark_sent(signal_id):
    conn = get_conn()
    conn.execute("UPDATE signals SET status='sent', sent_at=datetime('now') WHERE id=?", (signal_id,))
    conn.commit()
    conn.close()

def set_signal_result(signal_id, result, entry_num=1):
    conn = get_conn()
    conn.execute("""
        INSERT INTO signal_results (signal_id, entry_num, result) VALUES (?,?,?)
    """, (signal_id, entry_num, result))
    # update overall result
    final = result if entry_num == 1 or result == 'win' else result
    conn.execute("UPDATE signals SET result=?, status='closed' WHERE id=?", (final, signal_id))
    conn.commit()
    conn.close()

def list_signals(limit=50):
    conn = get_conn()
    rows = conn.execute("""
        SELECT s.*, 
               (SELECT COUNT(*) FROM signal_results r WHERE r.signal_id=s.id) as result_count
        FROM signals s ORDER BY s.id DESC LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

def get_signal(signal_id):
    conn = get_conn()
    row = conn.execute("SELECT * FROM signals WHERE id=?", (signal_id,)).fetchone()
    conn.close()
    return dict(row) if row else None

def get_signal_results(signal_id):
    conn = get_conn()
    rows = conn.execute("SELECT * FROM signal_results WHERE signal_id=? ORDER BY entry_num", (signal_id,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]

# ── Stats ─────────────────────────────────────

def get_stats():
    conn = get_conn()
    r = conn.execute("""
        SELECT
            COUNT(*) as total,
            SUM(CASE WHEN result='win'  THEN 1 ELSE 0 END) as wins,
            SUM(CASE WHEN result='loss' THEN 1 ELSE 0 END) as losses,
            SUM(CASE WHEN status='sent' OR status='pending' THEN 1 ELSE 0 END) as open
        FROM signals
    """).fetchone()
    conn.close()
    d = dict(r)
    d['win_rate'] = round(d['wins'] / d['total'] * 100, 1) if d['total'] else 0
    return d

# ── Settings ──────────────────────────────────

def get_settings():
    conn = get_conn()
    rows = conn.execute("SELECT * FROM settings").fetchall()
    conn.close()
    return {r['key']: r['value'] for r in rows}

def save_settings(data: dict):
    conn = get_conn()
    for k, v in data.items():
        conn.execute("INSERT OR REPLACE INTO settings (key,value) VALUES (?,?)", (k, str(v)))
    conn.commit()
    conn.close()
