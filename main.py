#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ᴘ.ʏ ʙᴏᴍʙᴇʀ — BOT
متن‌ها، کیبوردها، انیمیشن، روتر، زمان‌بندی، پشتیبانی.
"""

from __future__ import annotations

import json
import logging
import os
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests
import telebot
from telebot import types

import core
from core import (
    ALL_APIS, BOT_TOKEN, BRAND, CALL_APIS, COOLDOWN, COUNT_PRESETS, DURATION_PRESETS,
    Engine, FORCE_CHANNELS, LEVELS, LEVEL_ORDER, MAX_COUNT, MAX_DURATION, MIN_DURATION,
    MODES, OWNER_IDS, SMS_APIS, VERSION, is_valid_phone, jalali_pretty, jalali_str,
    jalali_to_timestamp, normalize_phone, start_job_loop, store,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s")
log = logging.getLogger("pybomber.bot")

if not BOT_TOKEN:
    raise SystemExit("BOT_TOKEN تنظیم نشده است.")

API_ROOT = f"https://api.telegram.org/bot{BOT_TOKEN}"
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML", disable_web_page_preview=True)

STATE: dict[int, dict] = {}
ACTIVE: dict[int, Engine] = {}
LAST_ATTACK: dict[int, float] = {}
JOIN_CACHE: dict[int, tuple[float, bool]] = {}
STATE_LOCK = threading.Lock()

JOIN_TTL = 30
STATE_TTL = 1800

LOAD = ["𝙿.𝚈 𝙱𝙾𝙼𝙱𝙴𝚁 •", "𝙿.𝚈 𝙱𝙾𝙼𝙱𝙴𝚁 ••", "𝙿.𝚈 𝙱𝙾𝙼𝙱𝙴𝚁 •••"]
DOTS = ["...", "..", "."]


# ═════════════════════════════ UI ═════════════════════════════
SEP = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
ARROW = "➜"
CHECK = "✓"
CROSS = "✕"
DOT = "•"
LIM = "≡"
ACC = "≃"
ETA = "≈"
SPD = "∿"
BACK_LABEL = "➜ بـازگـشـت"
UNLOCK, LOCK = "🔓", "🔒"


def btn(text, data, style=None):
    item = {"text": text, "callback_data": data}
    if style:
        item["style"] = style
    return item


def btn_url(text, url, style=None):
    item = {"text": text, "url": url}
    if style:
        item["style"] = style
    return item


def kb(*rows):
    return {"inline_keyboard": [list(r) for r in rows if r]}


def back(data="home", label=BACK_LABEL):
    return [btn(label, data, "danger")]


def bar(elapsed, total, width=10):
    ratio = min(1.0, elapsed / max(total, 1))
    filled = int(ratio * width)
    return f"{'▰' * filled}{'▱' * (width - filled)}"


def mmss(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def hhmmss(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"


def encode(keyboard):
    return json.dumps(keyboard, ensure_ascii=False) if keyboard else None


def plan_of(uid):
    return "owner" if uid in OWNER_IDS else store.plan_of(uid)


def is_premium(uid):
    return plan_of(uid) in ("premium", "owner")


def status_line(uid):
    plan = plan_of(uid)
    if plan == "owner":
        return "مالک"
    if plan == "premium":
        until = store.plan_until(uid)
        if until:
            left = max(0, until - int(time.time()))
            days = left // 86400
            return f"ویژه {DOT} {days} روز مانده"
        return "ویژه"
    return f"رایگان {DOT} سهمیه {store.quota_left(uid)}"


# ───────────────────────────── متن‌ها ─────────────────────────────
def welcome(name, uid, mention):
    return (
        f"<b>پی.وای بمبر │ {BRAND}</b>\n"
        f"ورژن : <b>{VERSION}</b>\n\n"
        f"— بزرگترین انجین ارسال انبوه [ OTC ] پیامک [ SMS ] و تماس [ CALL ] ایرانی و بین‌المللی\n\n"
        f"— قابلیت‌ها\n\n"
        f"- پشتیبانی از سرویس های معروف روبیکا، اسنپ، دیوار، تپسی، دیجی‌کالا، واتساپ، تلگرام، اینستاگرام، اوبر، اسنپ‌چت و توییتر و..\n"
        f"- بیش از ۷۰۰ آی‌پی زنده\n"
        f"- پروکسی هوشمند و چرخشی\n"
        f"- گزارش وضعیت زنده\n"
        f"- آمار کلی پیشرفته\n"
        f"- پشتیبانی از سه حالت قدرتمند\n"
        f"- حمله زمان‌بندی شده\n"
        f"- رابط کاربری ساده و آسان\n\n"
        f"{DOT} کاربر: {mention}\n"
        f"{DOT} شناسه: <code>{uid}</code>\n"
        f"{DOT} وضعیت: {status_line(uid)}\n"
        f"{DOT} سرویس پیامکی: {len(SMS_APIS):,}\n"
        f"{DOT} سرویس تماسی: {len(CALL_APIS):,}"
    )


def main_menu(owner):
    rows = [
        [btn("شروع حمله", "attack", "success")],
        [btn("آمار من", "me", "primary"), btn("آمار زنده", "live", "primary")],
        [btn("غیرفعال‌سازی شماره", "bl", "danger")],
        [btn("پشتیبانی", "support", "primary"), btn("راهنما", "help", "primary")],
        [btn("اشتراک", "plan", "primary")],
    ]
    if owner:
        rows.append([btn("پنل مالک", "admin", "danger")])
    return kb(*rows)


def force_join(missing):
    channels = "\n".join(f"{DOT} @{ch}" for ch in missing)
    return (f"<b>عضویت اجباری</b>\n{SEP}\n\nبرای استفاده ابتدا در کانال‌های زیر عضو شوید:\n\n"
            f"{channels}\n\nسپس «عضو شدم» را بزنید {ARROW}")


def force_join_kb(missing):
    rows = [[btn_url(f"@{ch}", f"https://t.me/{ch}", "primary")] for ch in missing]
    rows.append([btn(f"{CHECK} عضو شدم", "check_join", "success")])
    return kb(*rows)


def level_menu(premium):
    rows = []
    for key in LEVEL_ORDER:
        cfg = LEVELS[key]
        if cfg["rate"]:
            speed = (f"۱ در هر {int(1 / cfg['rate'])} ثانیه" if cfg["rate"] < 1
                     else f"{int(cfg['rate'] * 2)} در هر ۲ ثانیه")
        else:
            speed = "بی‌نهایت"
        mark = UNLOCK if premium else LOCK
        rows.append([btn(f"{cfg['label']} {mark} — {speed}", f"lv:{key}", "primary")])
    rows.append(back())
    return kb(*rows)


def mode_menu(premium):
    rows = []
    for key, label in MODES.items():
        mark = UNLOCK if premium else (LOCK if key != "SMS" else UNLOCK)
        rows.append([btn(f"{label} {mark}", f"md:{key}", "primary")])
    rows.append(back("attack", "➜ بـازگـشـت به سطح"))
    return kb(*rows)


def ask_target(level, mode):
    return (f"– سطح : {LEVELS[level]['label']}\n– نوع : {MODES[mode]}\n\n"
            "لطفا شماره مورد نظر خود «هدف» را ارسال کنید :\n\n"
            f"{DOT} 09123456789\n{DOT} 9123456789\n{DOT} +989123456789")


def ask_amount(target):
    chips = [btn(str(n), f"cn:{n}", "primary") for n in COUNT_PRESETS]
    rows = [chips[i:i + 3] for i in range(0, len(chips), 3)]
    rows.append([btn("مدت زمان", "askdur", "primary")])
    rows.append(back("attack", "➜ بـازگـشـت به نوع"))
    return (f"<b>مقدار حمله</b>\n{SEP}\nهدف: <code>{target}</code>\n\n"
            "تعداد درخواست را انتخاب کنید یا وارد کنید، "
            f"یا برای حمله زمان‌دار دکمه «مدت زمان» را بزنید.\n\n"
            f"سقف تعداد: {MAX_COUNT}")


def ask_duration(target):
    chips = [btn(f"{s} ثانیه" if s < 60 else f"{s // 60} دقیقه",
                 f"dr:{s}", "primary") for s in DURATION_PRESETS]
    rows = [chips[i:i + 3] for i in range(0, len(chips), 3)]
    rows.append([btn("تعداد درخواست", "askcnt", "primary")])
    rows.append(back("attack", "➜ بـازگـشـت به نوع"))
    return (f"<b>مدت زمان</b>\n{SEP}\nهدف: <code>{target}</code>\n\n"
            f"عددی بین {MIN_DURATION} تا {MAX_DURATION} ثانیه بفرستید "
            "یا یکی از بازه‌های آماده را انتخاب کنید.")


def confirm(target, level, mode, kind, value, premium):
    amount = f"{value} درخواست" if kind == "c" else f"{mmss(value)}"
    rows = [[btn(f"{CHECK} تایید و شروع", f"go:{kind}:{value}", "success")]]
    if premium:
        rows.append([btn("زمان‌بندی حمله", "sch", "primary")])
    rows.append(back("attack", "➜ بـازگـشـت"))
    return (
        f"<b>بازبینی نهایی</b>\n{SEP}\n"
        f"{DOT} هدف: <code>{target}</code>\n{DOT} سطح: <b>{LEVELS[level]['label']}</b>\n"
        f"{DOT} نوع: <b>{MODES[mode]}</b>\n{DOT} مقدار: <b>{amount}</b>\n{SEP}\n"
        f"در صورت تایید، عملیات آغاز می‌شود {ARROW}", kb(*rows)
    )


def load_frame(i):
    return f"<b>{LOAD[i % len(LOAD)]}</b>"


def live_frame(engine, snap, i):
    names = list(engine.last_names)
    name = random.choice(names) if names else "سرویس"
    elapsed = snap["elapsed"]

    if snap["amount"]:
        clock = f"{snap['attempts']} / {snap['amount']}"
        progress = bar(snap["attempts"], snap["amount"])
        eta = max(0, (snap["amount"] - snap["attempts"]) / max(snap["rps"], 0.3))
        head = f"درحـال حـمـله{DOTS[i % 3]} [{name}]"
    else:
        total = snap["duration"] or 1
        clock = f"{mmss(elapsed)} / {mmss(total)}"
        progress = bar(elapsed, total)
        eta = max(0, total - elapsed)
        head = f"درحـال حـمـله{DOTS[i % 3]} [{name}]"

    return (
        f"{head}\n\n"
        f"{DOT} شماره مورد نظر : <code>{snap['target']}</code>\n"
        f"{DOT} زمان : {clock}\n"
        f"{progress}\n\n"
        f"– گـزارش زنـده\n"
        f"{CHECK} عملیات موفق : {snap['sent']:,}\n"
        f"{CROSS} عملیات ناموفق : {snap['failed']:,}\n"
        f"{LIM} محدود شده : {snap['limited']:,}\n"
        f"{ACC} دقت تقریبی : {snap['accuracy']:.0f}%\n"
        f"{ETA} زمان باقی مانده تقریبی : {hhmmss(eta)}\n"
        f"{SPD} سرعت : {snap['rps']:.1f} برثانیه"
    )


def report(data, reason):
    if data["amount"]:
        amount = f"{data['attempts']} از {data['amount']} درخواست"
    else:
        amount = mmss(data["duration"] or 0)
    return (
        f"<b>{reason}</b>\n{SEP}\n"
        f"{DOT} هدف: <code>{data['target']}</code>\n"
        f"{DOT} سطح: <b>{LEVELS[data['level']]['label']}</b>\n"
        f"{DOT} نوع: <b>{MODES[data['mode']]}</b>\n"
        f"{DOT} مقدار: <b>{amount}</b>\n{SEP}\n"
        f"{CHECK} موفق: {data['sent']:,}\n"
        f"{CROSS} ناموفق: {data['failed']:,}\n"
        f"{LIM} محدودشده: {data['limited']:,}\n"
        f"{ACC} دقت: {data['accuracy']:.0f}%\n"
        f"{SPD} میانگین: {data['rps']:.1f} برثانیه"
    )


def blocked(target):
    return (f"<b>شماره غیرفعال است</b>\n{SEP}\n"
            f"<code>{normalize_phone(target)}</code> در فهرست غیرفعال‌ها ثبت شده است.\n\n"
            "حالت تماس روی این شماره کار می‌کند.")


def my_stats(user, history, jobs):
    lines = [
        "<b>آمـار مـن</b>", SEP,
        f"{DOT} کاربر: {user.get('first_name') or '—'}",
        f"{DOT} وضعیت: {status_line(user.get('id') or 0)}",
        f"{DOT} تعداد حملات: {user.get('total_attacks', 0):,}",
        f"{DOT} مجموع ارسال: {user.get('total_sent', 0):,}",
        SEP, "<b>آخـریـن عـمـلـیـات</b>",
    ]
    if history:
        for item in history:
            lines.append(
                f"{DOT} <code>{item['target']}</code> │ {item.get('level', '—')} │ "
                f"{CHECK} {item.get('sent', 0):,} │ {CROSS} {item.get('failed', 0):,}"
            )
    else:
        lines.append("هنوز عملیاتی ثبت نشده است.")

    if jobs:
        lines += [SEP, "<b>زمـان‌بنـدی‌هـا</b>"]
        for job in jobs:
            stamp = time.strftime("%m-%d %H:%M", time.localtime(job["run_at"]))
            lines.append(f"{DOT} <code>{job['target']}</code> │ {stamp} │ {job['status']}")
    return "\n".join(lines)


def live_stats(totals):
    return (
        f"<b>آمـار زنـده</b>\n{SEP}\n"
        f"{DOT} کاربران: {totals['users']:,}\n"
        f"{DOT} کاربران ویژه: {totals['premium']:,}\n"
        f"{DOT} حملات: {totals['attacks']:,}\n"
        f"{DOT} پیامک موفق: {totals['sent']:,}\n"
        f"{DOT} ناموفق: {totals['failed']:,}\n"
        f"{DOT} تماس: {totals['calls']:,}\n"
        f"{DOT} فهرست غیرفعال: {totals['blacklist']:,}\n"
        f"{DOT} تیکت باز: {totals['tickets']:,}\n"
        f"{DOT} سرویس‌ها: {len(ALL_APIS):,}\n{SEP}\n"
        f"به‌روزرسانی: {time.strftime('%H:%M:%S')}"
    )


def plan_text(uid):
    plan = plan_of(uid)
    if plan == "owner":
        return f"<b>اشتراک شما :</b>\n{SEP}\nوضعیت : مالک\nاعتبار : همیشگی\nسهمیه روزانه : نامحدود"
    if plan == "premium":
        until = store.plan_until(uid)
        tail = "همیشگی" if not until else time.strftime("%Y-%m-%d", time.localtime(until))
        return f"<b>اشتراک شما :</b>\n{SEP}\nوضعیت : ویژه\nاعتبار : {tail}\nسهمیه روزانه : نامحدود"
    return (f"<b>اشتراک شما :</b>\n{SEP}\nوضعیت : رایگان\n"
            f"اعتبار : —\nسهمیه روزانه : {store.quota_left(uid)}\n\n"
            "«برای خرید اشتراک ویژه با پشتیبانی در تماس باشید.»")


def help_text():
    return (
        f"<b>راهنما</b>\n{SEP}\n"
        "<b>سطوح ارسال</b>\n"
        f"{DOT} ضعیف — یک درخواست در هر ۵ ثانیه، مخصوص استفاده سبک\n"
        f"{DOT} معمولی — ده درخواست در هر ۲ ثانیه\n"
        f"{DOT} ویژه — بدون محدودیت نرخ، تمام ظرفیت سرویس‌ها\n\n"
        "<b>نوع ارسال</b>\n"
        f"{DOT} {MODES['SMS']} — فقط پیامک\n"
        f"{DOT} {MODES['CALL']} — فقط تماس\n"
        f"{DOT} {MODES['NUCLEAR']} — هر دو هم‌زمان\n\n"
        "<b>مقدار حمله</b>\n"
        "دو روش وجود دارد: تعداد درخواست، یا مدت زمان. در روش تعدادی، عملیات "
        "دقیقا پس از رسیدن به عدد مشخص‌شده پایان می‌یابد.\n\n"
        "<b>حمله زمان‌بندی شده</b>\n"
        "مخصوص نسخه ویژه. تاریخ خورشیدی و ساعت تهران را انتخاب می‌کنید و ربات "
        "در همان لحظه عملیات را خودکار آغاز می‌کند.\n\n"
        "<b>سه حالت نتیجه</b>\n"
        f"{DOT} موفق — پاسخ سرویس پذیرفته شده\n"
        f"{DOT} محدودشده — سرویس نرخ ارسال را بسته\n"
        f"{DOT} ناموفق — رد شده، خطای منطقی یا خطای شبکه\n\n"
        f"<b>دقت گزارش</b>\n"
        "هر پاسخ با کد وضعیت و بدنه‌اش ارزیابی می‌شود. درصد دقت فقط روی "
        "پاسخ‌های قابل‌تفکیک محاسبه می‌شود و درخواست‌های محدودشده را شامل نمی‌شود.\n\n"
        f"<b>غیرفعال‌سازی شماره</b>\n"
        "شماره را ثبت می‌کنید تا ارسال پیامک روی آن انجام نشود. حالت تماس "
        "همچنان فعال می‌ماند.\n\n"
        f"<b>دستورها</b>\n"
        f"{DOT} /start — منوی اصلی\n{DOT} /cancel — توقف عملیات\n"
        f"{DOT} /stats — آمار کلی\n{DOT} /id — شناسه شما"
    )


def support_text():
    return (f"لطفا پیام خود را برای پشتیبانی درقالب متن / رسانه ارسال کنید :\n\n"
            f"{DOT} متن، عکس، ویدیو و فایل پذیرفته می‌شود\n"
            f"{DOT} پاسخ در همین ربات دریافت می‌شود")


def admin_menu():
    bl = "روشن" if store.get_setting("allow_bl", "0") == "1" else "خاموش"
    sp = "روشن" if store.get_setting("support_on", "1") == "1" else "خاموش"
    return kb(
        [btn("پیام همگانی", "a:bc", "primary"), btn("پیام به کاربر", "a:dm", "primary")],
        [btn("دادن اشتراک", "a:grant", "success"), btn("گرفتن اشتراک", "a:revoke", "danger")],
        [btn("مسدودسازی", "a:block", "danger"), btn("رفع مسدودی", "a:unblock", "success")],
        [btn("آمار تفصیلی", "a:stats", "primary"), btn("پایش زنده", "a:monitor", "danger")],
        [btn("فهرست کاربران", "a:users:0", "primary"), btn("جستجوی کاربر", "a:find", "primary")],
        [btn("فهرست غیرفعال", "a:bl", "danger"), btn("سلامت سرویس‌ها", "a:health", "primary")],
        [btn(f"غیرفعال‌سازی کاربران: {bl}", "a:tog_bl", "primary")],
        [btn(f"پشتیبانی: {sp}", "a:tog_sup", "primary")],
        [btn("تنظیمات", "a:set", "primary"), btn("نسخه پشتیبان", "a:backup", "success")],
        back(),
    )


def bl_panel(items):
    lines = ["<b>فهرست غیرفعال</b>", SEP]
    if items:
        lines += [f"{DOT} <code>{i['phone']}</code> │ <code>{i['added_by']}</code>" for i in items]
    else:
        lines.append("خالی است.")
    return "\n".join(lines)


def health_panel(best, worst):
    lines = ["<b>سلامت سرویس‌ها</b>", SEP, "<b>سالم‌ترین</b>"]
    lines += [f"{DOT} {r['score']:+d} │ {r['key']}" for r in best] or ["داده‌ای نیست."]
    lines += [SEP, "<b>ضعیف‌ترین</b>"]
    lines += [f"{DOT} {r['score']:+d} │ {r['key']}" for r in worst] or ["داده‌ای نیست."]
    return "\n".join(lines)


def settings_text():
    values = {
        "سرویس کل": f"{len(ALL_APIS):,}",
        "سرویس پیامکی": f"{len(SMS_APIS):,}",
        "سرویس تماسی": f"{len(CALL_APIS):,}",
        "سقف مدت": f"{MAX_DURATION} ثانیه",
        "سقف تعداد": MAX_COUNT,
        "فاصله حملات": f"{COOLDOWN} ثانیه",
        "سهمیه رایگان": "۱ روزانه",
        "مالکان": "، ".join(map(str, OWNER_IDS)),
        "کانال‌ها": "، ".join(FORCE_CHANNELS) or "—",
    }
    return "<b>تنظیمات</b>\n" + SEP + "\n" + "\n".join(f"{DOT} {k}: {v}" for k, v in values.items())


# ═══════════════════════ لایه خام تلگرام ═══════════════════════
def _call(method, **payload):
    try:
        return requests.post(f"{API_ROOT}/{method}", json=payload, timeout=30).json()
    except requests.RequestException as exc:
        log.warning("%s failed: %s", method, exc)
        return {"ok": False}


def send(chat_id, text, keyboard=None):
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
               "disable_web_page_preview": True}
    markup = encode(keyboard)
    if markup:
        payload["reply_markup"] = markup
    return _call("sendMessage", **payload)


def edit(chat_id, message_id, text, keyboard=None):
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"}
    markup = encode(keyboard)
    if markup:
        payload["reply_markup"] = markup
    return _call("editMessageText", **payload)


def copy_to(chat_id, from_chat_id, message_id, keyboard=None):
    payload = {"chat_id": chat_id, "from_chat_id": from_chat_id, "message_id": message_id}
    markup = encode(keyboard)
    if markup:
        payload["reply_markup"] = markup
    return _call("copyMessage", **payload)


def answer(cb_id, text="", alert=False):
    return _call("answerCallbackQuery", callback_query_id=cb_id, text=text, show_alert=alert)


# ═════════════════════════ دسترسی ═════════════════════════
def is_owner(uid):
    return uid in OWNER_IDS


def joined(uid, channel):
    try:
        resp = requests.get(f"{API_ROOT}/getChatMember",
                            params={"chat_id": f"@{channel}", "user_id": uid}, timeout=10).json()
        return bool(resp.get("ok")) and resp["result"]["status"] in ("member", "administrator", "creator")
    except requests.RequestException:
        return False


def missing_channels(uid):
    if is_owner(uid) or not FORCE_CHANNELS:
        return []
    cached = JOIN_CACHE.get(uid)
    if cached and time.time() - cached[0] < JOIN_TTL:
        return [] if cached[1] else list(FORCE_CHANNELS)
    missing = [c for c in FORCE_CHANNELS if not joined(uid, c)]
    JOIN_CACHE[uid] = (time.time(), not missing)
    return missing


def gate(chat_id, uid):
    missing = missing_channels(uid)
    if missing:
        send(chat_id, force_join(missing), force_join_kb(missing))
        return False
    user = store.get_user(uid)
    if user and user["is_blocked"] and not is_owner(uid):
        send(chat_id, "<b>دسترسی مسدود است</b>")
        return False
    return True


# ═════════════════════════ وضعیت ═════════════════════════
def set_state(uid, **kwargs):
    with STATE_LOCK:
        STATE[uid] = {"ts": time.time(), **kwargs}


def pop_state(uid):
    with STATE_LOCK:
        return STATE.pop(uid, None)


def peek_state(uid):
    with STATE_LOCK:
        return STATE.get(uid)


def purge_loop():
    while True:
        time.sleep(120)
        cutoff = time.time() - STATE_TTL
        with STATE_LOCK:
            for uid in [k for k, v in STATE.items() if v["ts"] < cutoff]:
                STATE.pop(uid, None)


def running(uid):
    return sum(1 for e in ACTIVE.values() if e.uid == uid and not e.stopped)


def max_running(uid):
    return 3 if is_owner(uid) else (2 if store.plan_of(uid) == "premium" else 1)


def home(chat_id, message_id, uid):
    pop_state(uid)
    user = store.get_user(uid) or {}
    mention = f'<a href="tg://user?id={uid}">{user.get("first_name") or "کاربر"}</a>'
    edit(chat_id, message_id, welcome(user.get("first_name") or "کاربر", uid, mention),
         main_menu(is_owner(uid)))


# ═════════════════════════ دستورها ═════════════════════════
@bot.message_handler(commands=["start"])
def cmd_start(m: types.Message):
    uid = m.from_user.id
    store.touch_user(uid, m.from_user.username or "", m.from_user.first_name or "")
    if not gate(m.chat.id, uid):
        return
    mention = f'<a href="tg://user?id={uid}">{m.from_user.first_name or "کاربر"}</a>'
    send(m.chat.id, welcome(m.from_user.first_name or "کاربر", uid, mention), main_menu(is_owner(uid)))


@bot.message_handler(commands=["panel"])
def cmd_panel(m: types.Message):
    if is_owner(m.from_user.id):
        send(m.chat.id, "<b>پنل مالک</b>", admin_menu())


@bot.message_handler(commands=["id"])
def cmd_id(m: types.Message):
    send(m.chat.id, f"شناسه شما: <code>{m.from_user.id}</code>")


@bot.message_handler(commands=["stats"])
def cmd_stats(m: types.Message):
    if gate(m.chat.id, m.from_user.id):
        send(m.chat.id, live_stats(store.totals()))


@bot.message_handler(commands=["cancel"])
def cmd_cancel(m: types.Message):
    uid = m.from_user.id
    active = [e for e in ACTIVE.values() if e.uid == uid and not e.stopped]
    if not active:
        send(m.chat.id, "عملیات فعالی ندارید.")
        return
    for engine in active:
        engine.stop("درخواست کاربر")
    send(m.chat.id, f"{len(active)} عملیات در حال توقف است.")


# ═════════════════════════ روتر ═════════════════════════
@bot.callback_query_handler(func=lambda _: True)
def on_cb(cb: types.CallbackQuery):
    uid = cb.from_user.id
    chat_id = cb.message.chat.id
    message_id = cb.message.message_id
    data = cb.data or ""

    store.touch_user(uid, cb.from_user.username or "", cb.from_user.first_name or "")

    missing = missing_channels(uid)
    if missing:
        answer(cb.id, "ابتدا در کانال‌ها عضو شوید.", alert=True)
        edit(chat_id, message_id, force_join(missing), force_join_kb(missing))
        return

    user = store.get_user(uid)
    if user and user["is_blocked"] and not is_owner(uid):
        answer(cb.id, "دسترسی شما مسدود است.", alert=True)
        return

    answer(cb.id)
    try:
        route(chat_id, message_id, uid, data)
    except Exception:
        log.exception("cb %s", data)
        edit(chat_id, message_id, "خطای غیرمنتظره رخ داد.", kb(back()))


def route(chat_id, message_id, uid, data):
    state = peek_state(uid) or {}

    if data == "home":
        home(chat_id, message_id, uid)
    elif data == "admin":
        if not is_owner(uid):
            edit(chat_id, message_id, "دسترسی ندارید.", kb(back()))
            return
        edit(chat_id, message_id, "<b>پنل مالک</b>", admin_menu())
    elif data == "check_join":
        JOIN_CACHE.pop(uid, None)
        miss = missing_channels(uid)
        if miss:
            edit(chat_id, message_id, force_join(miss), force_join_kb(miss))
        else:
            edit(chat_id, message_id, f"{CHECK} عضویت تایید شد. /start را بزنید.")
    elif data == "attack":
        set_state(uid, step="level")
        edit(chat_id, message_id, "لطفا سطح بمبر را انتخاب کنید :", level_menu(is_premium(uid)))
    elif data.startswith("lv:"):
        level = data.split(":", 1)[1]
        if not is_premium(uid) and level != "weak":
            answer(cb_id_dummy := "", "", alert=False)
        set_state(uid, step="mode", level=level)
        edit(chat_id, message_id, "لطفا نوع بمبر را انتخاب کنید :", mode_menu(is_premium(uid)))
    elif data.startswith("md:"):
        mode = data.split(":", 1)[1]
        level = state.get("level", "weak")
        if not is_premium(uid) and mode != "SMS":
            set_state(uid, step="target", level=level, mode=mode)
            edit(chat_id, message_id,
                 f"– سطح : {LEVELS[level]['label']}\n– نوع : {MODES[mode]}\n\n"
                 "این نوع مخصوص نسخه ویژه است. با این حال انتخاب شد.",
                 kb(back("attack", "➜ بـازگـشـت به نوع")))
            return
        set_state(uid, step="target", level=level, mode=mode)
        edit(chat_id, message_id, ask_target(level, mode), kb(back("attack", "➜ بـازگـشـت به نوع")))
    elif data == "askcnt":
        edit(chat_id, message_id, ask_amount(state.get("target", "—")), kb(back("attack")))
    elif data == "askdur":
        edit(chat_id, message_id, ask_duration(state.get("target", "—")), kb(back("attack")))
    elif data.startswith("cn:"):
        set_state(uid, **{k: v for k, v in state.items() if k != "ts"}, kind="c",
                  value=int(data.split(":", 1)[1]), step="confirm")
        edit(chat_id, message_id,
             *confirm(state["target"], state["level"], state["mode"], "c",
                      int(data.split(":", 1)[1]), is_premium(uid)))
    elif data.startswith("dr:"):
        seconds = int(data.split(":", 1)[1])
        set_state(uid, **{k: v for k, v in state.items() if k != "ts"}, kind="d",
                  value=seconds, step="confirm")
        edit(chat_id, message_id,
             *confirm(state["target"], state["level"], state["mode"], "d", seconds, is_premium(uid)))
    elif data == "sch":
        if not is_premium(uid):
            edit(chat_id, message_id, "زمان‌بندی مخصوص نسخه ویژه است.", kb(back("attack")))
            return
        rows = [[btn(f"{jalali_pretty(jalali_str(d))}", f"sd:{jalali_str(d)}", "primary")] for d in range(4)]
        rows.append(back("attack", "➜ بـازگـشـت"))
        edit(chat_id, message_id, "<b>تاریخ اجرا را انتخاب کنید</b>", kb(*rows))
    elif data.startswith("sd:"):
        jdate = data.split(":", 1)[1]
        set_state(uid, **{k: v for k, v in state.items() if k != "ts"}, jdate=jdate, step="hour")
        hours = [f"{h:02d}" for h in range(0, 24)]
        rows = [hours[i:i + 6] for i in range(0, 24, 6)]
        rows = [[btn(h, f"sh:{h}", "primary") for h in row] for row in rows]
        rows.append(back("sch", "➜ بـازگـشـت به تاریخ"))
        edit(chat_id, message_id, f"<b>ساعت اجرا</b> — {jalali_pretty(jdate)}", kb(*rows))
    elif data.startswith("sh:"):
        hour = int(data.split(":", 1)[1])
        set_state(uid, **{k: v for k, v in state.items() if k != "ts"}, hour=hour, step="minute")
        mins = ["00", "15", "30", "45"]
        rows = [[btn(m, f"sm:{m}", "primary") for m in mins]]
        rows.append(back(f"sd:{state.get('jdate')}", "➜ بـازگـشـت به ساعت"))
        edit(chat_id, message_id,
             f"<b>دقیقه اجرا</b> — {jalali_pretty(state['jdate'])} ساعت {hour:02d}", kb(*rows))
    elif data.startswith("sm:"):
        minute = int(data.split(":", 1)[1])
        create_job(chat_id, message_id, uid, state, minute)
    elif data.startswith("go:"):
        _, kind, value = data.split(":")
        launch(chat_id, message_id, uid, state["target"], state["level"], state["mode"], kind, int(value))
    elif data.startswith("stop:"):
        engine = ACTIVE.get(int(data.split(":", 1)[1]))
        if engine and not engine.stopped:
            engine.stop("درخواست کاربر")
        else:
            edit(chat_id, message_id, "عملیات فعالی وجود ندارد.", kb(back()))
    elif data == "live":
        edit(chat_id, message_id, live_stats(store.totals()),
             kb([btn("تازه‌سازی", "live", "primary")], back()))
    elif data == "me":
        user = store.get_user(uid) or {}
        edit(chat_id, message_id, my_stats(user, store.user_attacks(uid), store.user_jobs(uid)), kb(back()))
    elif data == "plan":
        edit(chat_id, message_id, plan_text(uid), kb(back()))
    elif data == "help":
        edit(chat_id, message_id, help_text(), kb(back()))
    elif data == "support":
        if store.get_setting("support_on", "1") != "1":
            edit(chat_id, message_id, "پشتیبانی موقتا بسته است.", kb(back()))
            return
        set_state(uid, step="support")
        edit(chat_id, message_id, support_text(), kb(back()))
    elif data == "bl":
        if not is_premium(uid) and store.get_setting("allow_bl", "0") != "1":
            edit(chat_id, message_id,
                 "شماره‌ای را که می‌خواهید بمبر روی آن غیرفعال باشد ارسال کنید\n\n"
                 "درحال‌حاضر دسترسی به این قابلیت برای شما ممکن نیست !", kb(back()))
            return
        set_state(uid, step="bl")
        edit(chat_id, message_id,
             "شماره‌ای را که می‌خواهید بمبر روی آن غیرفعال باشد ارسال کنید", kb(back()))
    elif data.startswith("t:r:"):
        _, _, ticket_id, target_uid = data.split(":")
        set_state(uid, step="reply", ticket=int(ticket_id), to=int(target_uid))
        edit(chat_id, message_id, "پاسخ خود را بفرستید:", kb(back("admin")))
    elif data.startswith("a:"):
        if is_owner(uid):
            admin_route(chat_id, message_id, uid, data)


def create_job(chat_id, message_id, uid, state, minute):
    try:
        stamp = jalali_to_timestamp(state["jdate"], state["hour"], minute)
    except Exception:
        edit(chat_id, message_id, "تاریخ نامعتبر.", kb(back("attack")))
        return
    if stamp <= int(time.time()) + 30:
        edit(chat_id, message_id, "این زمان گذشته است. زمان دیگری انتخاب کنید.", kb(back("attack")))
        return

    duration = state["value"] if state["kind"] == "d" else None
    amount = state["value"] if state["kind"] == "c" else None
    store.add_job(uid, state["target"], state["mode"], state["level"], duration, amount, stamp)
    pop_state(uid)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(stamp))
    edit(chat_id, message_id,
         f"{CHECK} <b>زمان‌بندی ثبت شد</b>\n\n"
         f"{DOT} هدف: <code>{state['target']}</code>\n{DOT} اجرا: {when}\n"
         f"{DOT} سطح: {LEVELS[state['level']]['label']}", kb(back()))


def admin_route(chat_id, message_id, uid, data):
    panel = back("admin", "➜ بـازگـشـت به پنل")
    cancel = back("admin", "➜ انصراف")

    if data == "a:bc":
        set_state(uid, step="bc")
        edit(chat_id, message_id, "متن پیام همگانی را بفرستید.", kb(cancel))
    elif data == "a:dm":
        set_state(uid, step="dm_id")
        edit(chat_id, message_id, "شناسه عددی کاربر:", kb(cancel))
    elif data == "a:grant":
        set_state(uid, step="grant_id")
        edit(chat_id, message_id, "شناسه عددی برای دادن اشتراک:", kb(cancel))
    elif data == "a:revoke":
        set_state(uid, step="revoke")
        edit(chat_id, message_id, "شناسه عددی برای گرفتن اشتراک:", kb(cancel))
    elif data == "a:block":
        set_state(uid, step="block")
        edit(chat_id, message_id, "شناسه عددی برای مسدودسازی:", kb(cancel))
    elif data == "a:unblock":
        set_state(uid, step="unblock")
        edit(chat_id, message_id, "شناسه عددی برای رفع مسدودی:", kb(cancel))
    elif data == "a:find":
        set_state(uid, step="find")
        edit(chat_id, message_id, "شناسه عددی یا نام کاربری:", kb(cancel))
    elif data == "a:stats":
        edit(chat_id, message_id, live_stats(store.totals()), kb(panel))
    elif data == "a:monitor":
        edit(chat_id, message_id, live_stats(store.totals()),
             kb([btn("تازه‌سازی", "a:monitor", "primary")], panel))
    elif data == "a:health":
        edit(chat_id, message_id,
             health_panel(store.top_endpoints(8, True), store.top_endpoints(8, False)),
             kb([btn("تازه‌سازی", "a:health", "primary")], panel))
    elif data.startswith("a:users:"):
        users_page(chat_id, message_id, int(data.rsplit(":", 1)[1]))
    elif data == "a:bl":
        edit(chat_id, message_id, bl_panel(store.blacklist_list()),
             kb([btn("افزودن", "a:bl_add", "danger"), btn("حذف", "a:bl_del", "success")], panel))
    elif data == "a:bl_add":
        set_state(uid, step="bl_add")
        edit(chat_id, message_id, "شماره برای افزودن:", kb(cancel))
    elif data == "a:bl_del":
        set_state(uid, step="bl_del")
        edit(chat_id, message_id, "شماره برای حذف:", kb(cancel))
    elif data == "a:tog_bl":
        new = "0" if store.get_setting("allow_bl", "0") == "1" else "1"
        store.set_setting("allow_bl", new)
        edit(chat_id, message_id, "<b>پنل مالک</b>", admin_menu())
    elif data == "a:tog_sup":
        new = "0" if store.get_setting("support_on", "1") == "1" else "1"
        store.set_setting("support_on", new)
        edit(chat_id, message_id, "<b>پنل مالک</b>", admin_menu())
    elif data == "a:set":
        edit(chat_id, message_id, settings_text(), kb(panel))
    elif data == "a:backup":
        try:
            with open(store.path, "rb") as handle:
                bot.send_document(chat_id, handle, caption="نسخه پشتیبان")
        except Exception as exc:
            send(chat_id, f"خطا: <code>{exc}</code>")


def users_page(chat_id, message_id, page):
    users = store.all_users()
    per = 10
    chunk = users[page * per:(page + 1) * per]
    lines = [f"<b>کاربران</b> │ صفحه {page + 1}", SEP]
    for u in chunk:
        mark = "مسدود" if u["is_blocked"] else ("ویژه" if u.get("plan") == "premium" else "رایگان")
        lines.append(f"{DOT} <code>{u['id']}</code> │ {u['first_name'] or '—'} │ {mark}")
    if not chunk:
        lines.append("خالی")
    nav = []
    if page > 0:
        nav.append(btn("قبلی", f"a:users:{page - 1}", "primary"))
    if (page + 1) * per < len(users):
        nav.append(btn("بعدی", f"a:users:{page + 1}", "primary"))
    rows = [nav] if nav else []
    rows.append(back("admin", "➜ بـازگـشـت به پنل"))
    edit(chat_id, message_id, "\n".join(lines), kb(*rows))


# ═════════════════════════ اجرای حمله ═════════════════════════
def launch(chat_id, message_id, uid, target, level, mode, kind, value, announce=True):
    if running(uid) >= max_running(uid):
        edit(chat_id, message_id, "به سقف عملیات همزمان رسیده‌اید.", kb(back()))
        return

    remaining = COOLDOWN - (time.time() - LAST_ATTACK.get(uid, 0))
    if remaining > 0 and not is_owner(uid) and announce:
        edit(chat_id, message_id, f"{remaining:.0f} ثانیه دیگر تلاش کنید.", kb(back()))
        return

    if not is_premium(uid):
        if level != "weak" or mode != "SMS":
            edit(chat_id, message_id, "این ترکیب مخصوص نسخه ویژه است.", kb(back()))
            return
        if (store.quota_left(uid) or 0) <= 0:
            edit(chat_id, message_id, "سهمیه امروز تمام شد.", kb(back()))
            return

    target = normalize_phone(target)
    if mode != "CALL" and store.is_blacklisted(target):
        edit(chat_id, message_id, blocked(target), kb(back()))
        return

    duration = value if kind == "d" else None
    amount = value if kind == "c" else None
    engine = Engine(target, mode, level, uid, duration=duration, amount=amount)
    ACTIVE[uid] = engine
    LAST_ATTACK[uid] = time.time()
    store.consume_quota(uid)
    pop_state(uid)

    stop_kb = kb([btn("✕ تـوقـف", f"stop:{uid}", "danger")])
    edit(chat_id, message_id, load_frame(0), stop_kb)

    def animator():
        start = time.monotonic()
        i = 0
        while not engine.finished.is_set():
            elapsed = time.monotonic() - start
            if elapsed < 1.6:
                edit(chat_id, message_id, load_frame(i), stop_kb)
                delay = 0.55
            else:
                snap = engine.snapshot(elapsed)
                edit(chat_id, message_id, live_frame(engine, snap, i), stop_kb)
                if snap["amount"]:
                    delay = 12
                else:
                    d = snap["duration"] or 0
                    delay = 60 if d > 900 else 30 if d > 300 else 15 if d > 60 else 8
            i += 1
            time.sleep(delay)

    threading.Thread(target=animator, daemon=True).start()

    def runner():
        result = engine.run()
        store.log_attack(uid, target, mode, level, int(result["elapsed"]),
                         result["sent"], result["failed"], result["limited"], result["calls"])
        ACTIVE.pop(uid, None)
        time.sleep(1.0)

        if result.get("blocked"):
            edit(chat_id, message_id, blocked(target), kb(back()))
            return
        if engine.abort_reason:
            reason = f"عملیات متوقف شد — {engine.abort_reason}"
        elif engine.stopped:
            reason = "عملیات متوقف شد"
        else:
            reason = "عملیات به پایان رسید"
        edit(chat_id, message_id, report(result, reason), kb(back()))

    threading.Thread(target=runner, daemon=True).start()


def job_handler(job):
    uid = job["user_id"]
    store.touch_user(uid, "", "")
    kind = "c" if job["amount"] else "d"
    value = job["amount"] or job["duration"]
    msg = send(uid, f"<b>زمان‌بندی فعال شد</b>\n\n{DOT} هدف: <code>{job['target']}</code>")
    if msg.get("ok"):
        launch(uid, msg["result"]["message_id"], uid, job["target"], job["level"],
               job["mode"], kind, value, announce=False)
        store.job_status(job["id"], "done")
    else:
        store.job_status(job["id"], "failed")


# ═════════════════════════ متن و رسانه ═════════════════════════
@bot.message_handler(func=lambda _: True, content_types=["text", "photo", "video", "document", "voice"])
def on_any(m: types.Message):
    uid = m.from_user.id
    chat_id = m.chat.id
    store.touch_user(uid, m.from_user.username or "", m.from_user.first_name or "")

    if not gate(chat_id, uid):
        return

    state = peek_state(uid)
    step = (state or {}).get("step")
    text = (m.text or "").strip()

    if step == "support":
        handle_support(m, uid)
        return

    if step == "reply" and is_owner(uid):
        handle_reply(m, uid, state)
        return

    if not state:
        send(chat_id, "برای شروع از /start استفاده کنید.", main_menu(is_owner(uid)))
        return

    if step == "target":
        if not is_valid_phone(text):
            send(chat_id, "شماره معتبر نیست. نمونه: <code>09123456789</code>")
            return
        state["target"] = normalize_phone(text)
        state["step"] = "amount"
        send(chat_id, ask_amount(state["target"]), kb(back("attack", "➜ بـازگـشـت به نوع")))
        return

    if step in ("amount", "confirm"):
        if text.isdigit():
            number = int(text)
            if 1 <= number <= MAX_COUNT:
                state["kind"] = "c"
                state["value"] = number
                state["step"] = "confirm"
                body, keyboard = confirm(state["target"], state["level"], state["mode"],
                                         "c", number, is_premium(uid))
                send(chat_id, body, keyboard)
                return
        send(chat_id, f"عدد بین ۱ و {MAX_COUNT} بفرستید، یا از دکمه‌ها استفاده کنید.")
        return

    if step == "bl":
        if not is_valid_phone(text):
            send(chat_id, "شماره معتبر نیست.")
            return
        phone = store.blacklist_add(text, uid, "user")
        pop_state(uid)
        send(chat_id, f"<code>{phone}</code> غیرفعال شد.", kb(back()))
        return

    if is_owner(uid):
        admin_text(chat_id, uid, step, text, state)


def handle_support(m: types.Message, uid: int):
    ticket = store.new_ticket(uid)
    keyboard = kb([btn("پاسخ", f"t:r:{ticket}:{uid}", "primary")])
    header = (f"<b>تیکت #{ticket}</b>\n"
              f"{DOT} کاربر: {m.from_user.first_name or '—'}\n"
              f"{DOT} شناسه: <code>{uid}</code>")
    for owner in OWNER_IDS:
        send(owner, header, keyboard)
        copy_to(owner, m.chat.id, m.message_id)
    pop_state(uid)
    send(m.chat.id, f"{CHECK} پیام شما ثبت شد. شماره تیکت: <code>{ticket}</code>", kb(back()))


def handle_reply(m: types.Message, uid: int, state: dict):
    target = state.get("to")
    ticket = state.get("ticket")
    send(target, f"<b>پاسخ پشتیبانی</b>\n{DOT} تیکت <code>{ticket}</code>")
    copy_to(target, m.chat.id, m.message_id)
    if ticket:
        store.close_ticket(int(ticket))
    pop_state(uid)
    send(m.chat.id, f"{CHECK} پاسخ ارسال شد.", kb(back("admin")))


def admin_text(chat_id, uid, step, text, state):
    if step == "bc":
        pop_state(uid)
        users = store.all_users()
        send(chat_id, f"ارسال به {len(users)} کاربر آغاز شد.")
        ok = 0
        for u in users:
            if send(u["id"], f"<b>پیام مدیریت</b>\n\n{text}").get("ok"):
                ok += 1
            time.sleep(0.04)
        send(chat_id, f"ارسال شد: {ok} از {len(users)}")
        return
    if step == "dm_id":
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        state["to"] = int(text)
        state["step"] = "dm_text"
        send(chat_id, "متن پیام:")
        return
    if step == "dm_text":
        pop_state(uid)
        ok = send(int(state["to"]), f"<b>پیام مدیریت</b>\n\n{text}").get("ok")
        send(chat_id, "ارسال شد." if ok else "ناموفق.")
        return
    if step == "grant_id":
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        state["to"] = int(text)
        state["step"] = "grant_days"
        send(chat_id, "مدت به روز. برای همیشگی ۰ بفرستید.")
        return
    if step == "grant_days":
        if not text.isdigit():
            send(chat_id, "عدد روز را بفرستید.")
            return
        target, days = int(state["to"]), int(text)
        store.set_plan(target, days)
        pop_state(uid)
        send(chat_id, f"<code>{target}</code> اشتراک گرفت ({'همیشگی' if days == 0 else f'{days} روز'}).")
        return
    if step == "revoke":
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        target = int(text)
        store.revoke_plan(target)
        pop_state(uid)
        send(chat_id, f"اشتراک <code>{target}</code> برداشته شد.")
        return
    if step in ("block", "unblock"):
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        target = int(text)
        store.set_blocked(target, step == "block")
        pop_state(uid)
        send(chat_id, f"<code>{target}</code> {'مسدود' if step == 'block' else 'آزاد'} شد.")
        return
    if step == "find":
        pop_state(uid)
        q = text.lstrip("@").lower()
        found = [u for u in store.all_users() if str(u["id"]) == q or (u["username"] or "").lower() == q]
        if not found:
            send(chat_id, "کاربری یافت نشد.")
            return
        for u in found[:5]:
            send(chat_id, f"<code>{u['id']}</code>\n{u['first_name'] or '—'}\n"
                          f"@{u['username'] or '—'}\nوضعیت: {u.get('plan') or 'free'}\n"
                          f"حملات: {u['total_attacks']}")
        return
    if step in ("bl_add", "bl_del"):
        if not is_valid_phone(text):
            send(chat_id, "شماره معتبر نیست.")
            return
        pop_state(uid)
        if step == "bl_add":
            phone = store.blacklist_add(text, uid, "admin")
            send(chat_id, f"<code>{phone}</code> اضافه شد.")
        else:
            phone = normalize_phone(text)
            ok = store.blacklist_remove(phone)
            send(chat_id, f"<code>{phone}</code> حذف شد." if ok else "در فهرست نبود.")
        return


# ═════════════════════════ سلامت و اجرا ═════════════════════════
START_TS = time.time()


def health_server():
    port = os.getenv("PORT")
    if not port:
        return

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"bot": BRAND, "version": VERSION, "status": "ok",
                               "uptime": int(time.time() - START_TS),
                               "endpoints": len(ALL_APIS), "active": len(ACTIVE)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log.info("health on :%s", port)


def bootstrap():
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception:
        log.exception("delete_webhook")
    try:
        bot.set_my_commands([
            types.BotCommand("start", "منوی اصلی"),
            types.BotCommand("cancel", "توقف عملیات"),
            types.BotCommand("stats", "آمار کلی"),
            types.BotCommand("id", "شناسه من"),
        ])
    except Exception:
        log.exception("set_my_commands")


def main():
    log.info("%s %s │ owners=%s │ endpoints=%s", BRAND, VERSION, OWNER_IDS, len(ALL_APIS))
    threading.Thread(target=purge_loop, daemon=True).start()
    health_server()
    bootstrap()
    start_job_loop(job_handler)
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=25,
                                 allowed_updates=["message", "callback_query"])
        except Exception:
            log.exception("polling crashed")
            time.sleep(5)


if __name__ == "__main__":
    main()
