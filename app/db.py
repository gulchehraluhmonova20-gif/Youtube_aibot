"""Ma'lumotlar bazasi qatlami (SQLite lokal + PostgreSQL Vercel/production)."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import ssl
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
import weakref

import aiosqlite

from . import catalog, config

_SQLITE_LOCKS: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
    weakref.WeakKeyDictionary()
)
_PG_INIT_DONE = False
_SQLITE_INIT_PATH: str | None = None


def is_postgres() -> bool:
    return bool(config.DATABASE_URL)


def _sqlite_lock() -> asyncio.Lock:
    loop = asyncio.get_running_loop()
    lock = _SQLITE_LOCKS.get(loop)
    if lock is None:
        lock = asyncio.Lock()
        _SQLITE_LOCKS[loop] = lock
    return lock


class NotEnoughBalance(Exception):
    def __init__(self, balance: int, need: int):
        self.balance = balance
        self.need = need
        super().__init__("Balans yetarli emas")


class NotFound(Exception):
    pass


class InvalidState(Exception):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _row(row) -> dict | None:
    return dict(row) if row is not None else None


def _pg_sql(sql: str) -> str:
    parts = sql.split("?")
    if len(parts) == 1:
        return sql
    out = [parts[0]]
    for idx, part in enumerate(parts[1:], start=1):
        out.append(f"${idx}{part}")
    return "".join(out)


def _pg_rowcount(status: str) -> int:
    try:
        return int(status.split()[-1])
    except (ValueError, IndexError):
        return 0


SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tg_id INTEGER UNIQUE NOT NULL,
    username TEXT,
    first_name TEXT,
    balance INTEGER NOT NULL DEFAULT 0,
    tariff TEXT NOT NULL DEFAULT 'free',
    tariff_until TEXT,
    ai_credits INTEGER NOT NULL DEFAULT 0,
    is_admin INTEGER NOT NULL DEFAULT 0,
    bonus_given INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    service_key TEXT NOT NULL,
    title TEXT NOT NULL,
    price INTEGER NOT NULL,
    details TEXT,
    result TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);

CREATE TABLE IF NOT EXISTS transactions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    kind TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tx_user ON transactions(user_id);

CREATE TABLE IF NOT EXISTS ai_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    cost INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_user ON ai_messages(user_id);

CREATE TABLE IF NOT EXISTS topups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    amount INTEGER NOT NULL,
    method TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_topups_user ON topups(user_id);
"""

SCHEMA_POSTGRES = """
CREATE TABLE IF NOT EXISTS users (
    id SERIAL PRIMARY KEY,
    tg_id BIGINT UNIQUE NOT NULL,
    username TEXT,
    first_name TEXT,
    balance BIGINT NOT NULL DEFAULT 0,
    tariff TEXT NOT NULL DEFAULT 'free',
    tariff_until TEXT,
    ai_credits INTEGER NOT NULL DEFAULT 0,
    is_admin INTEGER NOT NULL DEFAULT 0,
    bonus_given INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    service_key TEXT NOT NULL,
    title TEXT NOT NULL,
    price BIGINT NOT NULL,
    details TEXT,
    result TEXT,
    status TEXT NOT NULL DEFAULT 'new',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_user ON orders(user_id);

CREATE TABLE IF NOT EXISTS transactions (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    amount BIGINT NOT NULL,
    kind TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_tx_user ON transactions(user_id);

CREATE TABLE IF NOT EXISTS ai_messages (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    content TEXT NOT NULL,
    cost BIGINT NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_user ON ai_messages(user_id);

CREATE TABLE IF NOT EXISTS topups (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    amount BIGINT NOT NULL,
    method TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_topups_user ON topups(user_id);
"""


class _DbSession:
    """SQLite va PostgreSQL uchun yagona interfeys."""

    def __init__(self, conn, postgres: bool):
        self._conn = conn
        self.postgres = postgres

    async def execute(self, sql: str, params: tuple = ()) -> int:
        if self.postgres:
            status = await self._conn.execute(_pg_sql(sql), *params)
            return _pg_rowcount(status)
        cur = await self._conn.execute(sql, params)
        return cur.rowcount

    async def insert_id(self, sql: str, params: tuple = ()) -> int:
        if self.postgres:
            row = await self._conn.fetchrow(_pg_sql(sql) + " RETURNING id", *params)
            return int(row["id"])
        cur = await self._conn.execute(sql, params)
        return int(cur.lastrowid)

    async def fetchone(self, sql: str, params: tuple = ()) -> dict | None:
        if self.postgres:
            row = await self._conn.fetchrow(_pg_sql(sql), *params)
            return _row(row)
        cur = await self._conn.execute(sql, params)
        return _row(await cur.fetchone())

    async def fetchall(self, sql: str, params: tuple = ()) -> list[dict]:
        if self.postgres:
            rows = await self._conn.fetch(_pg_sql(sql), *params)
            return [dict(r) for r in rows]
        cur = await self._conn.execute(sql, params)
        return [dict(r) for r in await cur.fetchall()]

    async def fetchval(self, sql: str, params: tuple = ()):
        if self.postgres:
            return await self._conn.fetchval(_pg_sql(sql), *params)
        cur = await self._conn.execute(sql, params)
        row = await cur.fetchone()
        return row[0] if row is not None else None

    async def advisory_lock(self, key: int) -> None:
        if self.postgres:
            await self._conn.execute("SELECT pg_advisory_xact_lock($1)", key)


def _pg_connect_args(dsn: str) -> tuple[str, dict]:
    """Neon/Supabase DSN dagi libpq parametrlarini asyncpg ga moslaydi."""
    parts = urlsplit(dsn)
    kept: list[tuple[str, str]] = []
    sslmode = ""
    for k, v in parse_qsl(parts.query, keep_blank_values=True):
        lk = k.lower()
        if lk == "sslmode":
            sslmode = v.lower()
        elif lk in ("channel_binding", "connect_timeout"):
            continue
        else:
            kept.append((k, v))

    clean_dsn = urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), parts.fragment))
    kwargs: dict = {"statement_cache_size": 0}
    if sslmode == "disable":
        kwargs["ssl"] = False
    elif sslmode in ("require", "verify-ca", "verify-full", "prefer") or "neon.tech" in parts.netloc:
        kwargs["ssl"] = ssl.create_default_context()
    return clean_dsn, kwargs


async def _connect_pg():
    import asyncpg

    clean_dsn, kwargs = _pg_connect_args(config.DATABASE_URL)
    return await asyncpg.connect(clean_dsn, **kwargs)


async def init_db() -> None:
    global _PG_INIT_DONE, _SQLITE_INIT_PATH
    if is_postgres():
        conn = await _connect_pg()
        try:
            await conn.execute(SCHEMA_POSTGRES)
            await conn.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS result TEXT")
            _PG_INIT_DONE = True
        finally:
            await conn.close()
        return

    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    db = await aiosqlite.connect(config.DB_PATH)
    try:
        await db.execute("PRAGMA busy_timeout=5000")
        await db.execute("PRAGMA journal_mode=WAL")
        await db.executescript(SCHEMA_SQLITE)
        cur = await db.execute("PRAGMA table_info(orders)")
        cols = {row[1] for row in await cur.fetchall()}
        if "result" not in cols:
            await db.execute("ALTER TABLE orders ADD COLUMN result TEXT")
        await db.commit()
        _SQLITE_INIT_PATH = str(config.DB_PATH)
    finally:
        await db.close()


async def _ensure_init() -> None:
    if is_postgres():
        if not _PG_INIT_DONE:
            await init_db()
    else:
        if _SQLITE_INIT_PATH != str(config.DB_PATH):
            await init_db()


@asynccontextmanager
async def _session(write: bool = False):
    await _ensure_init()
    if is_postgres():
        conn = await _connect_pg()
        try:
            if write:
                async with conn.transaction():
                    yield _DbSession(conn, True)
            else:
                yield _DbSession(conn, True)
        finally:
            await conn.close()
        return

    async def _open_sqlite():
        db = await aiosqlite.connect(config.DB_PATH)
        db.row_factory = aiosqlite.Row
        await db.execute("PRAGMA busy_timeout=5000")
        await db.execute("PRAGMA foreign_keys=ON")
        return db

    if write:
        async with _sqlite_lock():
            db = await _open_sqlite()
            try:
                sess = _DbSession(db, False)
                yield sess
                await db.commit()
            except Exception:
                await db.rollback()
                raise
            finally:
                await db.close()
    else:
        db = await _open_sqlite()
        try:
            yield _DbSession(db, False)
        finally:
            await db.close()


async def _refresh_tariff(db: _DbSession, user: dict) -> dict:
    until = user.get("tariff_until")
    if user.get("tariff") != "free" and until and until < now_iso():
        await db.execute(
            "UPDATE users SET tariff='free', tariff_until=NULL WHERE id=?",
            (user["id"],),
        )
        user["tariff"] = "free"
        user["tariff_until"] = None
    return user


async def _get_by_tg(db: _DbSession, tg_id: int, for_update: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if (for_update and db.postgres) else ""
    return await db.fetchone(f"SELECT * FROM users WHERE tg_id=?{suffix}", (tg_id,))


async def _get_by_id(db: _DbSession, uid: int, for_update: bool = False) -> dict | None:
    suffix = " FOR UPDATE" if (for_update and db.postgres) else ""
    return await db.fetchone(f"SELECT * FROM users WHERE id=?{suffix}", (uid,))


async def ensure_user(tg_id: int, username: str | None = None, first_name: str | None = None) -> dict:
    """Userni topadi yoki yaratadi. Ilk 15 userga bonus beriladi."""
    async with _session(write=True) as db:
        await db.advisory_lock(1001)
        user = await _get_by_tg(db, tg_id, for_update=True)
        if user:
            await db.execute(
                "UPDATE users SET username=?, first_name=? WHERE id=?",
                (username, first_name, user["id"]),
            )
            if tg_id in config.ADMIN_IDS and not user["is_admin"]:
                await db.execute("UPDATE users SET is_admin=1 WHERE id=?", (user["id"],))
            await _refresh_tariff(db, user)
            total = int(await db.fetchval("SELECT COUNT(*) FROM users") or 0)
            user = await _get_by_tg(db, tg_id)
            user["just_created"] = False
            user["bonus_received"] = False
            user["bonus_left"] = max(0, config.BONUS_USERS - total)
            return user

        total = int(await db.fetchval("SELECT COUNT(*) FROM users") or 0)
        bonus = config.BONUS_AMOUNT if total < config.BONUS_USERS else 0
        is_admin = 1 if (tg_id in config.ADMIN_IDS or (not config.ADMIN_IDS and total == 0)) else 0
        created = now_iso()

        uid = await db.insert_id(
            """INSERT INTO users (tg_id, username, first_name, balance, is_admin, bonus_given, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (tg_id, username, first_name, bonus, is_admin, 1 if bonus else 0, created),
        )
        if bonus:
            await db.execute(
                """INSERT INTO transactions (user_id, amount, kind, note, created_at)
                   VALUES (?, ?, 'bonus', ?, ?)""",
                (uid, bonus, "🎁 Ilk 15 foydalanuvchi bonusi", created),
            )

        user = await _get_by_id(db, uid)
        user["just_created"] = True
        user["bonus_received"] = bool(bonus)
        user["bonus_left"] = max(0, config.BONUS_USERS - (total + 1))
        return user


async def get_user(tg_id: int) -> dict | None:
    async with _session(write=True) as db:
        user = await _get_by_tg(db, tg_id)
        if not user:
            return None
        user = await _refresh_tariff(db, user)
        total = int(await db.fetchval("SELECT COUNT(*) FROM users") or 0)
        user["bonus_left"] = max(0, config.BONUS_USERS - total)
        return user


async def get_user_by_id(uid: int) -> dict | None:
    async with _session(write=True) as db:
        user = await _get_by_id(db, uid)
        if not user:
            return None
        return await _refresh_tariff(db, user)


async def count_users() -> int:
    async with _session() as db:
        return int(await db.fetchval("SELECT COUNT(*) FROM users") or 0)


async def change_balance(user_id: int, delta: int, kind: str, note: str) -> int | None:
    """Balansni o'zgartiradi. Natija: yangi balans yoki None (yetarli emas)."""
    async with _session(write=True) as db:
        updated = await db.execute(
            "UPDATE users SET balance = balance + ? WHERE id=? AND balance + ? >= 0",
            (delta, user_id, delta),
        )
        if updated == 0:
            return None
        await db.execute(
            "INSERT INTO transactions (user_id, amount, kind, note, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, delta, kind, note, now_iso()),
        )
        bal = await db.fetchval("SELECT balance FROM users WHERE id=?", (user_id,))
        return int(bal)


async def create_order(tg_id: int, service_key: str, details: str) -> tuple[dict, dict]:
    """Buyurtma yaratadi va pulni yechadi. (order, user) qaytaradi."""
    service = catalog.SERVICE_MAP.get(service_key)
    if not service:
        raise NotFound("Xizmat topilmadi")

    async with _session(write=True) as db:
        user = await _get_by_tg(db, tg_id, for_update=True)
        if not user:
            raise NotFound("Foydalanuvchi topilmadi")
        user = await _refresh_tariff(db, user)

        price = catalog.price_with_discount(service["price"], user["tariff"])
        if user["balance"] < price:
            raise NotEnoughBalance(user["balance"], price)

        await db.execute(
            "UPDATE users SET balance = balance - ? WHERE id=? AND balance >= ?",
            (price, user["id"], price),
        )
        order_id = await db.insert_id(
            """INSERT INTO orders (user_id, service_key, title, price, details, status, created_at)
               VALUES (?, ?, ?, ?, ?, 'new', ?)""",
            (user["id"], service_key, service["title"], price, details.strip(), now_iso()),
        )
        await db.execute(
            "INSERT INTO transactions (user_id, amount, kind, note, created_at) VALUES (?, ?, 'order', ?, ?)",
            (user["id"], -price, f"Buyurtma #{order_id}: {service['title']}", now_iso()),
        )

        order = await db.fetchone("SELECT * FROM orders WHERE id=?", (order_id,))
        user = await _get_by_tg(db, tg_id)
        return order, user


async def list_orders(user_id: int, limit: int = 50) -> list[dict]:
    async with _session() as db:
        return await db.fetchall(
            "SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )


async def recent_orders(limit: int = 10) -> list[dict]:
    async with _session() as db:
        return await db.fetchall(
            """SELECT o.*, u.tg_id, u.first_name, u.username
               FROM orders o JOIN users u ON u.id=o.user_id
               ORDER BY o.id DESC LIMIT ?""",
            (limit,),
        )


async def list_transactions(user_id: int, limit: int = 50) -> list[dict]:
    async with _session() as db:
        return await db.fetchall(
            "SELECT * FROM transactions WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )


async def charge_ai(tg_id: int) -> tuple[str, int]:
    """AI xabar uchun to'lov. ('credit', 0) yoki ('balance', 400)."""
    async with _session(write=True) as db:
        user = await _get_by_tg(db, tg_id, for_update=True)
        if not user:
            raise NotFound("Foydalanuvchi topilmadi")
        user = await _refresh_tariff(db, user)

        if user["ai_credits"] > 0:
            await db.execute(
                "UPDATE users SET ai_credits = ai_credits - 1 WHERE id=? AND ai_credits > 0",
                (user["id"],),
            )
            return "credit", 0

        if user["balance"] < config.MESSAGE_PRICE:
            raise NotEnoughBalance(user["balance"], config.MESSAGE_PRICE)

        await db.execute(
            "UPDATE users SET balance = balance - ? WHERE id=? AND balance >= ?",
            (config.MESSAGE_PRICE, user["id"], config.MESSAGE_PRICE),
        )
        await db.execute(
            "INSERT INTO transactions (user_id, amount, kind, note, created_at) VALUES (?, ?, 'ai', ?, ?)",
            (user["id"], -config.MESSAGE_PRICE, "AI chat xabari", now_iso()),
        )
        return "balance", config.MESSAGE_PRICE


async def refund_ai(user_id: int, method: str, amount: int) -> None:
    async with _session(write=True) as db:
        if method == "credit":
            await db.execute("UPDATE users SET ai_credits = ai_credits + 1 WHERE id=?", (user_id,))
        elif amount:
            await db.execute("UPDATE users SET balance = balance + ? WHERE id=?", (amount, user_id))
            await db.execute(
                "INSERT INTO transactions (user_id, amount, kind, note, created_at) VALUES (?, ?, 'refund', ?, ?)",
                (user_id, amount, "AI xatoligi uchun qaytarildi", now_iso()),
            )


async def log_ai(user_id: int, role: str, content: str, cost: int = 0) -> None:
    async with _session(write=True) as db:
        await db.execute(
            "INSERT INTO ai_messages (user_id, role, content, cost, created_at) VALUES (?, ?, ?, ?, ?)",
            (user_id, role, content, cost, now_iso()),
        )


async def ai_history(user_id: int, limit: int = 10) -> list[dict]:
    async with _session() as db:
        rows = await db.fetchall(
            "SELECT role, content FROM ai_messages WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, limit),
        )
        rows.reverse()
        return rows


async def buy_tariff(tg_id: int, code: str) -> tuple[dict, dict]:
    tariff = catalog.TARIFF_MAP.get(code)
    if not tariff or code == "free":
        raise NotFound("Tarif topilmadi")

    async with _session(write=True) as db:
        user = await _get_by_tg(db, tg_id, for_update=True)
        if not user:
            raise NotFound("Foydalanuvchi topilmadi")
        user = await _refresh_tariff(db, user)

        order = {"free": 0, "pro": 1, "ultra": 2}
        if order.get(user["tariff"], 0) > order.get(code, 0):
            raise InvalidState("Sizda kuchliroq tarif faol. Uni uzaytirishingiz mumkin.")

        price = int(tariff["price"])
        if user["balance"] < price:
            raise NotEnoughBalance(user["balance"], price)

        base = _now()
        if user["tariff_until"]:
            try:
                current_until = datetime.fromisoformat(user["tariff_until"])
                if current_until > base:
                    base = current_until
            except ValueError:
                pass
        until = (base + timedelta(days=int(tariff["days"]))).isoformat(timespec="seconds")

        await db.execute(
            "UPDATE users SET balance = balance - ?, tariff=?, tariff_until=?, ai_credits = ai_credits + ? WHERE id=?",
            (price, code, until, int(tariff["ai_credits"]), user["id"]),
        )
        await db.execute(
            "INSERT INTO transactions (user_id, amount, kind, note, created_at) VALUES (?, ?, 'tariff', ?, ?)",
            (user["id"], -price, f"{tariff['title']} tarifi (30 kun)", now_iso()),
        )

        user = await _get_by_tg(db, tg_id)
        return user, tariff


async def create_topup(tg_id: int, amount: int, method: str) -> tuple[dict, dict]:
    async with _session(write=True) as db:
        user = await _get_by_tg(db, tg_id)
        if not user:
            raise NotFound("Foydalanuvchi topilmadi")
        topup_id = await db.insert_id(
            "INSERT INTO topups (user_id, amount, method, status, created_at) VALUES (?, ?, ?, 'pending', ?)",
            (user["id"], amount, method, now_iso()),
        )
        topup = await db.fetchone("SELECT * FROM topups WHERE id=?", (topup_id,))
        return topup, user


async def get_topup(topup_id: int) -> dict | None:
    async with _session() as db:
        return await db.fetchone("SELECT * FROM topups WHERE id=?", (topup_id,))


async def decide_topup(topup_id: int, approve: bool) -> tuple[dict, dict]:
    async with _session(write=True) as db:
        suffix = " FOR UPDATE" if db.postgres else ""
        topup = await db.fetchone(f"SELECT * FROM topups WHERE id=?{suffix}", (topup_id,))
        if not topup:
            raise NotFound("To'lov so'rovi topilmadi")
        if topup["status"] != "pending":
            raise InvalidState("Bu so'rov allaqachon ko'rib chiqilgan")

        status = "approved" if approve else "rejected"
        await db.execute("UPDATE topups SET status=? WHERE id=?", (status, topup_id))
        if approve:
            await db.execute(
                "UPDATE users SET balance = balance + ? WHERE id=?",
                (topup["amount"], topup["user_id"]),
            )
            await db.execute(
                "INSERT INTO transactions (user_id, amount, kind, note, created_at) VALUES (?, ?, 'topup', ?, ?)",
                (topup["user_id"], topup["amount"], f"Balans to'ldirish ({topup['method']})", now_iso()),
            )

        topup["status"] = status
        user = await _get_by_id(db, topup["user_id"])
        return topup, user


async def order_action(order_id: int, action: str, result_text: str | None = None) -> tuple[dict, dict]:
    """action: 'done' | 'cancel'. Bekor qilinsa pul qaytariladi."""
    async with _session(write=True) as db:
        suffix = " FOR UPDATE" if db.postgres else ""
        order = await db.fetchone(f"SELECT * FROM orders WHERE id=?{suffix}", (order_id,))
        if not order:
            raise NotFound("Buyurtma topilmadi")
        if order["status"] in ("done", "cancelled"):
            raise InvalidState("Buyurtma allaqachon yopilgan")

        if action == "done":
            if result_text is not None:
                await db.execute("UPDATE orders SET status='done', result=? WHERE id=?", (result_text, order_id))
                order["result"] = result_text
            else:
                await db.execute("UPDATE orders SET status='done' WHERE id=?", (order_id,))
            order["status"] = "done"
        elif action == "cancel":
            await db.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
            await db.execute(
                "UPDATE users SET balance = balance + ? WHERE id=?",
                (order["price"], order["user_id"]),
            )
            await db.execute(
                "INSERT INTO transactions (user_id, amount, kind, note, created_at) VALUES (?, ?, 'refund', ?, ?)",
                (order["user_id"], order["price"], f"Buyurtma #{order_id} bekor qilindi", now_iso()),
            )
            order["status"] = "cancelled"
        else:
            raise InvalidState("Noto'g'ri amal")

        user = await _get_by_id(db, order["user_id"])
        return order, user


async def admin_stats() -> dict:
    async with _session() as db:
        async def scalar(sql: str, params: tuple = ()) -> int:
            val = await db.fetchval(sql, params)
            return int(val or 0)

        return {
            "users": await scalar("SELECT COUNT(*) FROM users"),
            "balance": await scalar("SELECT COALESCE(SUM(balance),0) FROM users"),
            "orders": await scalar("SELECT COUNT(*) FROM orders"),
            "new_orders": await scalar("SELECT COUNT(*) FROM orders WHERE status='new'"),
            "done_orders": await scalar("SELECT COUNT(*) FROM orders WHERE status='done'"),
            "pending_topups": await scalar("SELECT COUNT(*) FROM topups WHERE status='pending'"),
            "ai_messages": await scalar("SELECT COUNT(*) FROM ai_messages WHERE role='user'"),
            "revenue": await scalar(
                "SELECT COALESCE(-SUM(amount),0) FROM transactions "
                "WHERE kind IN ('order','ai','tariff','refund')"
            ),
        }


async def pending_topups(limit: int = 20) -> list[dict]:
    async with _session() as db:
        return await db.fetchall(
            """SELECT t.*, u.tg_id, u.first_name, u.username
               FROM topups t JOIN users u ON u.id=t.user_id
               WHERE t.status='pending' ORDER BY t.id DESC LIMIT ?""",
            (limit,),
        )


async def admin_ids() -> list[int]:
    async with _session() as db:
        rows = await db.fetchall("SELECT tg_id FROM users WHERE is_admin=1")
        return [int(r["tg_id"]) for r in rows]
