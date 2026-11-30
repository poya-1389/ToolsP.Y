#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ᴘ.ʏ ʙᴏᴍʙᴇʀ — BOT
متن‌ها، کیبوردها، انیمیشن، روتر، اجرا.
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

from core import (
    ALL_APIS,
    BOT_TOKEN,
    BRAND,
    CALL_APIS,
    COOLDOWN,
    DURATION_PRESETS,
    Engine,
    FORCE_CHANNELS,
    LEVELS,
    MAX_DURATION,
    MIN_DURATION,
    MODES,
    OWNER_IDS,
    SMS_APIS,
    is_valid_phone,
    normalize_phone,
    store,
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
STATE_TTL = 900
FRAME_INTERVAL = 0.8
TYPE_DURATION = 4.0

TYPING = ["P", "P.", "P.Y", "P.Y ", "P.Y B", "P.Y Bo", "P.Y Bom", "P.Y Bomb", "P.Y Bombe", "P.Y Bomber"]
DOTS = ["...", "..", "."]
LOCK = "ᴄᴀʟʟ"


# ═════════════════════════════ UI ═════════════════════════════
SEP = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
ARROW = "➜"
BACK = "«"
CHECK = "✓"
CROSS = "✕"
DOT = "•"
LOCKED = "🔒"


def btn(text: str, data: str, style: str | None = None) -> dict:
    item = {"text": text, "callback_data": data}
    if style:
        item["style"] = style
    return item


def btn_url(text: str, url: str, style: str | None = None) -> dict:
    item = {"text": text, "url": url}
    if style:
        item["style"] = style
    return item


def kb(*rows) -> dict:
    return {"inline_keyboard": [list(r) for r in rows if r]}


def back(data: str = "home", label: str = f"{BACK} بازگشت") -> list[dict]:
    return [btn(label, data, "danger")]


def bar(elapsed: float, total: float, width: int = 10) -> str:
    ratio = min(1.0, elapsed / max(total, 1))
    filled = int(ratio * width)
    return f"{'▰' * filled}{'▱' * (width - filled)}"


def encode(keyboard: dict | None) -> str | None:
    return json.dumps(keyboard, ensure_ascii=False) if keyboard else None


def plan_of(uid: int) -> str:
    return "owner" if uid in OWNER_IDS else store.plan_of(uid)


def is_premium(uid: int) -> bool:
    return plan_of(uid) in ("premium", "owner")


def welcome(name: str, uid: int) -> str:
    plan = plan_of(uid)
    if plan == "owner":
        status = "مالک"
    elif plan == "premium":
        status = "ویژه — نامحدود"
    else:
        left = store.quota_left(uid)
        status = f"رایگان — سهمیه امروز: {left}"

    return (
        f"<b>{BRAND}</b>\n{SEP}\n"
        "موتور ارسال انبوه پیامک و تماس برای شماره‌های ایران.\n\n"
        f"{DOT} کاربر: {name}\n{DOT} شناسه: <code>{uid}</code>\n"
        f"{DOT} وضعیت: {status}\n"
        f"{DOT} سرویس پیامکی: <code>{len(SMS_APIS):,}</code>\n"
        f"{DOT} سرویس تماسی: <code>{len(CALL_APIS):,}</code>\n"
        f"{SEP}\n"
        "ارزیابی هر پاسخ در سه حالت موفق، محدودشده و ناموفق انجام می‌شود.\n"
        f"برای آغاز، «شروع حمله» را بزنید {ARROW}"
    )


def force_join(missing: list[str]) -> str:
    channels = "\n".join(f"{DOT} @{ch}" for ch in missing)
    return (
        "<b>عضویت اجباری</b>\n" + SEP +
        "\nبرای استفاده، ابتدا در کانال‌های زیر عضو شوید:\n\n"
        f"{channels}\n\nسپس «عضو شدم» را بزنید {ARROW}"
    )


def force_join_kb(missing: list[str]) -> dict:
    rows = [[btn_url(f"@{ch}", f"https://t.me/{ch}", "primary")] for ch in missing]
    rows.append([btn(f"{CHECK} عضو شدم", "check_join", "success")])
    return kb(*rows)


def main_menu(is_owner: bool) -> dict:
    rows = [
        [btn(f"{ARROW} شروع حمله", "attack", "success")],
        [btn("آمار زنده", "live", "primary"), btn("کارنامه من", "me", "success")],
        [btn("غیرفعال‌سازی شماره", "blacklist_user", "danger")],
        [btn("اشتراک", "plan", "primary"), btn("راهنما", "help", "primary")],
        [btn("پشتیبانی", "support", "primary")],
    ]
    if is_owner:
        rows.append([btn("پنل مدیریت", "admin", "danger")])
    return kb(*rows)


def level_menu(premium: bool) -> dict:
    def label(key: str) -> str:
        cfg = LEVELS[key]
        if cfg["rate"]:
            speed = f"۱ در هر {int(1 / cfg['rate'])} ثانیه" if cfg["rate"] < 1 else f"{int(cfg['rate'] * 2)} در هر ۲ ثانیه"
        else:
            speed = "بی‌نهایت"
        if not premium and key != "weak":
            return f"{LOCKED} {cfg['label']} — {speed}"
        return f"{ARROW} {cfg['label']} — {speed}"

    return kb(
        [btn(label("weak"), "level:weak", "primary")],
        [btn(label("normal"), "level:normal", "primary")],
        [btn(label("special"), "level:special", "danger")],
        back(),
    )


def mode_menu(premium: bool) -> dict:
    rows = []
    for key, label in MODES.items():
        if not premium and key != "SMS":
            rows.append([btn(f"{LOCKED} {label}", f"mode:{key}", "primary")])
        else:
            rows.append([btn(f"{ARROW} {label}", f"mode:{key}", "primary")])
    rows.append(back("attack", f"{BACK} تغییر سطح"))
    return kb(*rows)


def ask_target(level: str, mode: str) -> str:
    return (
        f"<b>سطح: {LEVELS[level]['label']} │ نوع: {MODES[mode]}</b>\n{SEP}\n"
        "شماره هدف را ارسال کنید.\n\n"
        f"{DOT} <code>09123456789</code>\n{DOT} <code>9123456789</code>\n{DOT} <code>+989123456789</code>"
    )


def ask_duration(target: str) -> str:
    return (
        f"<b>مدت زمان</b>\n{SEP}\nهدف: <code>{target}</code>\n\n"
        f"عددی بین {MIN_DURATION} تا {MAX_DURATION} ثانیه بفرستید "
        "یا یکی از بازه‌های آماده را انتخاب کنید."
    )


def duration_kb(target: str, level: str, mode: str) -> dict:
    chips = [btn(f"{s} ثانیه", f"dur:{level}:{mode}:{target}:{s}", "primary") for s in DURATION_PRESETS]
    rows = [chips[i:i + 3] for i in range(0, len(chips), 3)]
    rows.append(back("attack", f"{BACK} تغییر حالت"))
    return kb(*rows)


def confirm(target: str, level: str, mode: str, duration: int) -> str:
    return (
        f"<b>بازبینی نهایی</b>\n{SEP}\n"
        f"{DOT} هدف: <code>{target}</code>\n{DOT} سطح: <b>{LEVELS[level]['label']}</b>\n"
        f"{DOT} نوع: <b>{MODES[mode]}</b>\n{DOT} مدت: <b>{duration}</b> ثانیه\n{SEP}\n"
        f"در صورت تایید، عملیات آغاز می‌شود {ARROW}"
    )


def confirm_kb(target: str, level: str, mode: str, duration: int) -> dict:
    return kb(
        [btn(f"{CHECK} تایید و شروع", f"go:{level}:{mode}:{target}:{duration}", "success")],
        [btn("ویرایش مدت", f"redo:{level}:{mode}:{target}", "primary")],
        back(),
    )


def frame(engine: Engine, duration: int, elapsed: float, tick: int) -> str:
    if elapsed < TYPE_DURATION:
        idx = min(len(TYPING) - 1, int(elapsed / (TYPE_DURATION / len(TYPING))))
        head = f"<b>{TYPING[idx]}</b>"
        return head

    names = list(engine.last_names)
    name = random.choice(names) if names else "سرویس"
    head = f"درحال حمله{DOTS[tick % 3]} [{name}]"

    snap = engine.snapshot(elapsed)
    return (
        f"{head}\n{SEP}\n"
        f"{DOT} هدف: <code>{snap['target']}</code>\n"
        f"{DOT} زمان: <b>{elapsed:.0f}</b> / <b>{duration}</b> ثانیه\n"
        f"{bar(elapsed, duration)}\n{SEP}\n"
        f"{CHECK} موفق: <code>{snap['sent']:,}</code>\n"
        f"محدودشده: <code>{snap['limited']:,}</code>\n"
        f"{CROSS} ناموفق: <code>{snap['failed']:,}</code>\n"
        f"دقت: <code>{snap['accuracy']:.0f}%</code>\n"
        f"سرعت: <code>{snap['rps']:.1f}</code> بر ثانیه"
    )


def report(data: dict, duration: int, reason: str) -> str:
    return (
        f"<b>{reason}</b>\n{SEP}\n"
        f"{DOT} هدف: <code>{data['target']}</code>\n"
        f"{DOT} سطح: <b>{LEVELS[data['level']]['label']}</b>\n"
        f"{DOT} نوع: <b>{MODES[data['mode']]}</b>\n"
        f"{DOT} مدت: <b>{duration}</b> ثانیه\n{SEP}\n"
        f"{CHECK} موفق: <code>{data['sent']:,}</code>\n"
        f"محدودشده: <code>{data['limited']:,}</code>\n"
        f"{CROSS} ناموفق: <code>{data['failed']:,}</code>\n"
        f"کل تلاش: <code>{data['attempts']:,}</code>\n"
        f"دقت: <code>{data['accuracy']:.0f}%</code>\n"
        f"میانگین: <code>{data['rps']:.1f}</code> بر ثانیه"
    )


def blocked(target: str) -> str:
    return (
        f"<b>شماره غیرفعال است</b>\n{SEP}\n"
        f"<code>{normalize_phone(target)}</code> در فهرست غیرفعال‌ها ثبت شده و "
        "ارسال پیامک روی آن انجام نمی‌شود.\n\nحالت تماس روی این شماره کار می‌کند."
    )


def plan_text(uid: int) -> str:
    plan = plan_of(uid)
    if plan == "owner":
        return "<b>اشتراک</b>\n" + SEP + "\nوضعیت: مالک — دسترسی کامل و نامحدود."
    if plan == "premium":
        user = store.get_user(uid) or {}
        until = user.get("plan_until") or 0
        tail = "همیشگی" if until == 0 else time.strftime("%Y-%m-%d", time.localtime(until))
        return "<b>اشتراک</b>\n" + SEP + f"\nوضعیت: ویژه\nاعتبار تا: <code>{tail}</code>\nسهمیه روزانه: نامحدود"
    left = store.quota_left(uid)
    return (
        "<b>اشتراک</b>\n" + SEP +
        f"\nوضعیت: رایگان\nسهمیه امروز: <code>{left}</code>\n\n"
        "<b>در نسخه رایگان</b>\n"
        f"{DOT} فقط سطح ضعیف\n{DOT} فقط ارسال پیامک\n"
        f"{DOT} یک عملیات در روز\n\n"
        "<b>در نسخه ویژه</b>\n"
        f"{DOT} هر سه سطح، شامل ویژه\n{DOT} هر سه نوع ارسال\n"
        f"{DOT} سهمیه نامحدود\n{DOT} چند عملیات هم‌زمان\n\n"
        "برای فعال‌سازی به پشتیبانی پیام دهید."
    )


def my_stats(user: dict, history: list[dict]) -> str:
    lines = [
        "<b>کارنامه من</b>", SEP,
        f"{DOT} کاربر: {user.get('first_name') or '—'}",
        f"{DOT} تعداد حملات: <code>{user.get('total_attacks', 0):,}</code>",
        f"{DOT} مجموع ارسال: <code>{user.get('total_sent', 0):,}</code>",
        SEP, "<b>آخرین عملیات</b>",
    ]
    if history:
        for item in history:
            lines.append(
                f"{DOT} <code>{item['target']}</code> │ {item.get('level', '—')} │ "
                f"{item.get('sent', 0):,} موفق / {item.get('failed', 0):,} ناموفق"
            )
    else:
        lines.append("هنوز عملیاتی ثبت نشده است.")
    return "\n".join(lines)


def live_stats(totals: dict, stamp: str) -> str:
    return (
        f"<b>آمار زنده</b>\n{SEP}\n"
        f"{DOT} کاربران: <code>{totals['users']:,}</code>\n"
        f"{DOT} کاربران ویژه: <code>{totals['premium']:,}</code>\n"
        f"{DOT} حملات: <code>{totals['attacks']:,}</code>\n"
        f"{DOT} پیامک موفق: <code>{totals['sent']:,}</code>\n"
        f"{DOT} ناموفق: <code>{totals['failed']:,}</code>\n"
        f"{DOT} تماس: <code>{totals['calls']:,}</code>\n"
        f"{DOT} فهرست غیرفعال: <code>{totals['blacklist']:,}</code>\n"
        f"{DOT} سرویس‌ها: <code>{len(ALL_APIS):,}</code>\n{SEP}\n"
        f"به‌روزرسانی: {stamp}"
    )


def help_text() -> str:
    channels = "، ".join(f"@{c}" for c in FORCE_CHANNELS) or "—"
    return (
        f"<b>راهنمای استفاده</b>\n{SEP}\n"
        "۱. «شروع حمله» را بزنید\n۲. سطح را انتخاب کنید\n"
        "۳. نوع ارسال را انتخاب کنید\n۴. شماره هدف را بفرستید\n"
        "۵. مدت زمان را مشخص کنید\n۶. عملیات را تایید کنید\n\n"
        f"<b>سطح‌ها</b>\n{DOT} ضعیف: یک درخواست در هر ۵ ثانیه\n"
        f"{DOT} معمولی: ده درخواست در هر ۲ ثانیه\n{DOT} ویژه: بدون محدودیت\n\n"
        f"<b>نوع‌ها</b>\n{DOT} {MODES['SMS']}\n{DOT} {MODES['CALL']}\n{DOT} {MODES['NUCLEAR']}\n\n"
        f"<b>سه حالت نتیجه</b>\n{DOT} موفق: پاسخ پذیرفته‌شده\n"
        f"{DOT} محدودشده: سرویس نرخ ارسال را محدود کرده\n"
        f"{DOT} ناموفق: رد شده یا خطای شبکه\n\n"
        f"<b>دستورها</b>\n{DOT} /start — منوی اصلی\n{DOT} /cancel — توقف عملیات\n"
        f"{DOT} /stats — آمار کلی\n\nکانال‌ها: {channels}"
    )


def support_text(owner_links: str) -> str:
    channels = "، ".join(f"@{c}" for c in FORCE_CHANNELS) or "—"
    return f"<b>پشتیبانی</b>\n{SEP}\n{DOT} مدیران: {owner_links}\n{DOT} کانال‌ها: {channels}"


def admin_menu() -> dict:
    return kb(
        [btn("پیام همگانی", "a:broadcast", "primary"), btn("پیام به کاربر", "a:dm", "primary")],
        [btn("دادن اشتراک", "a:grant", "success"), btn("گرفتن اشتراک", "a:revoke", "danger")],
        [btn("مسدودسازی", "a:block", "danger"), btn("رفع مسدودی", "a:unblock", "success")],
        [btn("آمار تفصیلی", "a:stats", "primary"), btn("پایش زنده", "a:monitor", "danger")],
        [btn("فهرست کاربران", "a:users:0", "primary"), btn("جستجوی کاربر", "a:find", "primary")],
        [btn("فهرست غیرفعال", "a:bl", "danger"), btn("سلامت سرویس‌ها", "a:health", "primary")],
        [btn("تنظیمات", "a:settings", "primary"), btn("نسخه پشتیبان", "a:backup", "success")],
        back(),
    )


def blacklist_panel(items: list[dict]) -> str:
    lines = ["<b>فهرست غیرفعال</b>", SEP]
    if items:
        for item in items:
            lines.append(f"{DOT} <code>{item['phone']}</code> │ ثبت‌کننده: <code>{item['added_by']}</code>")
    else:
        lines.append("فهرست خالی است.")
    return "\n".join(lines)


def health_panel(best: list[dict], worst: list[dict]) -> str:
    lines = ["<b>سلامت سرویس‌ها</b>", SEP, "<b>سالم‌ترین</b>"]
    lines += [f"{DOT} <code>{r['score']:+d}</code> │ {r['key']}" for r in best] or ["داده‌ای ثبت نشده."]
    lines += [SEP, "<b>ضعیف‌ترین</b>"]
    lines += [f"{DOT} <code>{r['score']:+d}</code> │ {r['key']}" for r in worst] or ["داده‌ای ثبت نشده."]
    return "\n".join(lines)


def settings_text(values: dict) -> str:
    return "<b>تنظیمات جاری</b>\n" + SEP + "\n" + "\n".join(f"{DOT} {k}: <code>{v}</code>" for k, v in values.items())


# ═══════════════════════ لایه خام تلگرام ═══════════════════════
def _call(method: str, **payload) -> dict:
    try:
        return requests.post(f"{API_ROOT}/{method}", json=payload, timeout=30).json()
    except requests.RequestException as exc:
        log.warning("%s failed: %s", method, exc)
        return {"ok": False}


def send(chat_id: int, text: str, keyboard: dict | None = None) -> dict:
    payload = {"chat_id": chat_id, "text": text, "parse_mode": "HTML",
               "disable_web_page_preview": True}
    markup = encode(keyboard)
    if markup:
        payload["reply_markup"] = markup
    return _call("sendMessage", **payload)


def edit(chat_id: int, message_id: int, text: str, keyboard: dict | None = None) -> dict:
    payload = {"chat_id": chat_id, "message_id": message_id, "text": text, "parse_mode": "HTML"}
    markup = encode(keyboard)
    if markup:
        payload["reply_markup"] = markup
    return _call("editMessageText", **payload)


def answer(cb_id: str, text: str = "", alert: bool = False) -> dict:
    return _call("answerCallbackQuery", callback_query_id=cb_id, text=text, show_alert=alert)


# ═════════════════════════ دسترسی ═════════════════════════
def is_owner(uid: int) -> bool:
    return uid in OWNER_IDS


def joined(uid: int, channel: str) -> bool:
    try:
        resp = requests.get(f"{API_ROOT}/getChatMember",
                            params={"chat_id": f"@{channel}", "user_id": uid}, timeout=10).json()
        if not resp.get("ok"):
            return False
        return resp["result"]["status"] in ("member", "administrator", "creator")
    except requests.RequestException:
        return False


def missing_channels(uid: int) -> list[str]:
    if is_owner(uid) or not FORCE_CHANNELS:
        return []
    cached = JOIN_CACHE.get(uid)
    if cached and time.time() - cached[0] < JOIN_TTL:
        return [] if cached[1] else list(FORCE_CHANNELS)
    missing = [ch for ch in FORCE_CHANNELS if not joined(uid, ch)]
    JOIN_CACHE[uid] = (time.time(), not missing)
    return missing


def gate(chat_id: int, uid: int) -> bool:
    missing = missing_channels(uid)
    if missing:
        send(chat_id, force_join(missing), force_join_kb(missing))
        return False
    user = store.get_user(uid)
    if user and user["is_blocked"] and not is_owner(uid):
        send(chat_id, "<b>دسترسی مسدود است</b>\n\nمدیر دسترسی شما را غیرفعال کرده است.")
        return False
    return True


# ═════════════════════════ وضعیت ═════════════════════════
def set_state(uid: int, **kwargs) -> None:
    with STATE_LOCK:
        STATE[uid] = {"ts": time.time(), **kwargs}


def pop_state(uid: int) -> dict | None:
    with STATE_LOCK:
        return STATE.pop(uid, None)


def peek_state(uid: int) -> dict | None:
    with STATE_LOCK:
        return STATE.get(uid)


def purge_loop() -> None:
    while True:
        time.sleep(120)
        cutoff = time.time() - STATE_TTL
        with STATE_LOCK:
            for uid in [k for k, v in STATE.items() if v["ts"] < cutoff]:
                STATE.pop(uid, None)


def user_attacks(uid: int) -> int:
    return sum(1 for e in ACTIVE.values() if e.uid == uid and not e.stopped)


def max_attacks(uid: int) -> int:
    if is_owner(uid):
        return 3
    return 2 if store.plan_of(uid) == "premium" else 1


def home_screen(chat_id: int, message_id: int, uid: int) -> None:
    pop_state(uid)
    user = store.get_user(uid) or {}
    edit(chat_id, message_id, welcome(user.get("first_name") or "کاربر", uid), main_menu(is_owner(uid)))


# ═════════════════════════ دستورها ═════════════════════════
@bot.message_handler(commands=["start"])
def cmd_start(message: types.Message) -> None:
    uid = message.from_user.id
    store.touch_user(uid, message.from_user.username or "", message.from_user.first_name or "")
    if not gate(message.chat.id, uid):
        return
    send(message.chat.id, welcome(message.from_user.first_name or "کاربر", uid), main_menu(is_owner(uid)))


@bot.message_handler(commands=["panel"])
def cmd_panel(message: types.Message) -> None:
    if not is_owner(message.from_user.id):
        return
    send(message.chat.id, "<b>پنل مدیریت</b>", admin_menu())


@bot.message_handler(commands=["id"])
def cmd_id(message: types.Message) -> None:
    send(message.chat.id, f"شناسه شما: <code>{message.from_user.id}</code>")


@bot.message_handler(commands=["stats"])
def cmd_stats(message: types.Message) -> None:
    if not gate(message.chat.id, message.from_user.id):
        return
    send(message.chat.id, live_stats(store.totals(), time.strftime("%H:%M:%S")))


@bot.message_handler(commands=["cancel"])
def cmd_cancel(message: types.Message) -> None:
    uid = message.from_user.id
    running = [e for e in ACTIVE.values() if e.uid == uid and not e.stopped]
    if not running:
        send(message.chat.id, "عملیات فعالی ندارید.")
        return
    for engine in running:
        engine.stop("درخواست کاربر")
    send(message.chat.id, f"{len(running)} عملیات در حال توقف است.")


# ═════════════════════════ روتر ═════════════════════════
@bot.callback_query_handler(func=lambda _: True)
def on_callback(callback: types.CallbackQuery) -> None:
    uid = callback.from_user.id
    chat_id = callback.message.chat.id
    message_id = callback.message.message_id
    data = callback.data or ""

    store.touch_user(uid, callback.from_user.username or "", callback.from_user.first_name or "")

    missing = missing_channels(uid)
    if missing:
        answer(callback.id, "ابتدا در کانال‌ها عضو شوید.", alert=True)
        edit(chat_id, message_id, force_join(missing), force_join_kb(missing))
        return

    user = store.get_user(uid)
    if user and user["is_blocked"] and not is_owner(uid):
        answer(callback.id, "دسترسی شما مسدود است.", alert=True)
        return

    answer(callback.id)

    try:
        dispatch(chat_id, message_id, uid, data)
    except Exception:
        log.exception("callback: %s", data)
        edit(chat_id, message_id, "خطای غیرمنتظره رخ داد. دوباره تلاش کنید.", kb(back()))


def dispatch(chat_id: int, message_id: int, uid: int, data: str) -> None:
    if data == "home":
        home_screen(chat_id, message_id, uid)
    elif data == "admin":
        if not is_owner(uid):
            edit(chat_id, message_id, "دسترسی ندارید.", kb(back()))
            return
        edit(chat_id, message_id, "<b>پنل مدیریت</b>", admin_menu())
    elif data == "check_join":
        JOIN_CACHE.pop(uid, None)
        missing = missing_channels(uid)
        if missing:
            edit(chat_id, message_id, force_join(missing), force_join_kb(missing))
        else:
            edit(chat_id, message_id, f"{CHECK} عضویت تایید شد. /start را بزنید.")
    elif data == "attack":
        set_state(uid, step="level")
        edit(chat_id, message_id, "<b>سطح ارسال را انتخاب کنید</b>", level_menu(is_premium(uid)))
    elif data.startswith("level:"):
        level = data.split(":", 1)[1]
        if level not in LEVELS:
            return
        if not is_premium(uid) and level != "weak":
            answer(callback_id_dummy := "", "این سطح ویژه است.", alert=True)
        set_state(uid, step="mode", level=level)
        edit(chat_id, message_id, "<b>نوع ارسال را انتخاب کنید</b>", mode_menu(is_premium(uid)))
    elif data.startswith("mode:"):
        mode = data.split(":", 1)[1]
        state = peek_state(uid) or {}
        level = state.get("level", "weak")
        if not is_premium(uid) and mode != "SMS":
            set_state(uid, step="target", level=level, mode=mode)
            edit(chat_id, message_id,
                 f"<b>نوع {MODES.get(mode, mode)} ویژه است</b>\n\n"
                 "با این حال انتخاب شد. برای استفاده از آن به اشتراک ویژه نیاز دارید.",
                 kb(back("attack", f"{BACK} بازگشت")))
            return
        set_state(uid, step="target", level=level, mode=mode)
        edit(chat_id, message_id, ask_target(level, mode), kb(back("attack", f"{BACK} تغییر حالت")))
    elif data == "live":
        edit(chat_id, message_id, live_stats(store.totals(), time.strftime("%H:%M:%S")),
             kb([btn("تازه‌سازی", "live", "primary")], back()))
    elif data == "me":
        edit(chat_id, message_id, my_stats(store.get_user(uid) or {}, store.user_attacks(uid)), kb(back()))
    elif data == "plan":
        edit(chat_id, message_id, plan_text(uid), kb(back()))
    elif data == "help":
        edit(chat_id, message_id, help_text(), kb(back()))
    elif data == "support":
        links = " │ ".join(f'<a href="tg://user?id={o}">{o}</a>' for o in OWNER_IDS)
        edit(chat_id, message_id, support_text(links), kb(back()))
    elif data == "blacklist_user":
        set_state(uid, step="bl_user")
        edit(chat_id, message_id,
             "<b>غیرفعال‌سازی شماره</b>\n\nشماره‌ای را که می‌خواهید ارسال پیامک روی آن متوقف شود بفرستید.",
             kb(back()))
    elif data.startswith("dur:"):
        _, level, mode, target, seconds = data.split(":")
        edit(chat_id, message_id, confirm(target, level, mode, int(seconds)),
             confirm_kb(target, level, mode, int(seconds)))
    elif data.startswith("redo:"):
        _, level, mode, target = data.split(":")
        edit(chat_id, message_id, ask_duration(target), duration_kb(target, level, mode))
    elif data.startswith("go:"):
        _, level, mode, target, seconds = data.split(":")
        start_attack(chat_id, message_id, uid, target, level, mode, int(seconds))
    elif data.startswith("stop:"):
        engine = ACTIVE.get(int(data.split(":", 1)[1]))
        if engine and not engine.stopped:
            engine.stop("درخواست کاربر")
        else:
            edit(chat_id, message_id, "عملیات فعالی وجود ندارد.", kb(back()))
    elif data.startswith("a:"):
        if is_owner(uid):
            admin_route(chat_id, message_id, uid, data)


def admin_route(chat_id: int, message_id: int, uid: int, data: str) -> None:
    panel_back = back("admin", f"{BACK} بازگشت به پنل")
    cancel = back("admin", f"{CROSS} انصراف")

    if data == "a:broadcast":
        set_state(uid, step="broadcast")
        edit(chat_id, message_id, "متن پیام همگانی را بفرستید.", kb(cancel))
    elif data == "a:dm":
        set_state(uid, step="dm_id")
        edit(chat_id, message_id, "شناسه عددی کاربر را بفرستید.", kb(cancel))
    elif data == "a:grant":
        set_state(uid, step="grant_id")
        edit(chat_id, message_id, "شناسه عددی کاربر برای دادن اشتراک:", kb(cancel))
    elif data == "a:revoke":
        set_state(uid, step="revoke")
        edit(chat_id, message_id, "شناسه عددی کاربر برای گرفتن اشتراک:", kb(cancel))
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
        edit(chat_id, message_id, live_stats(store.totals(), time.strftime("%Y-%m-%d %H:%M:%S")), kb(panel_back))
    elif data == "a:monitor":
        edit(chat_id, message_id, live_stats(store.totals(), time.strftime("%H:%M:%S")),
             kb([btn("تازه‌سازی", "a:monitor", "primary")], panel_back))
    elif data == "a:health":
        edit(chat_id, message_id,
             health_panel(store.top_endpoints(8, True), store.top_endpoints(8, False)),
             kb([btn("تازه‌سازی", "a:health", "primary")], panel_back))
    elif data.startswith("a:users:"):
        render_users(chat_id, message_id, int(data.rsplit(":", 1)[1]))
    elif data == "a:bl":
        edit(chat_id, message_id, blacklist_panel(store.blacklist_list()),
             kb([btn("افزودن", "a:bl_add", "danger"), btn("حذف", "a:bl_remove", "success")], panel_back))
    elif data == "a:bl_add":
        set_state(uid, step="bl_add")
        edit(chat_id, message_id, "شماره برای افزودن:", kb(back("a:bl", f"{CROSS} انصراف")))
    elif data == "a:bl_remove":
        set_state(uid, step="bl_remove")
        edit(chat_id, message_id, "شماره برای حذف:", kb(back("a:bl", f"{CROSS} انصراف")))
    elif data == "a:settings":
        values = {
            "سرویس کل": f"{len(ALL_APIS):,}",
            "سرویس پیامکی": f"{len(SMS_APIS):,}",
            "سرویس تماسی": f"{len(CALL_APIS):,}",
            "سقف نخ": "بر اساس سطح",
            "سقف مدت": f"{MAX_DURATION} ثانیه",
            "فاصله بین حملات": f"{COOLDOWN} ثانیه",
            "سهمیه رایگان": "۱ در روز",
            "مدیران": "، ".join(map(str, OWNER_IDS)),
            "کانال‌ها": "، ".join(FORCE_CHANNELS) or "—",
        }
        edit(chat_id, message_id, settings_text(values), kb(panel_back))
    elif data == "a:backup":
        try:
            with open(store.path, "rb") as handle:
                bot.send_document(chat_id, handle, caption="نسخه پشتیبان دیتابیس")
        except Exception as exc:
            send(chat_id, f"خطا در تهیه نسخه پشتیبان: <code>{exc}</code>")


def render_users(chat_id: int, message_id: int, page: int) -> None:
    users = store.all_users()
    per_page = 10
    chunk = users[page * per_page:(page + 1) * per_page]
    lines = [f"<b>فهرست کاربران</b> │ صفحه {page + 1}", SEP]
    for item in chunk:
        mark = "مسدود" if item["is_blocked"] else ("ویژه" if item.get("plan") == "premium" else "رایگان")
        lines.append(f"{DOT} <code>{item['id']}</code> │ {item['first_name'] or '—'} │ {mark}")
    if not chunk:
        lines.append("خالی")

    nav = []
    if page > 0:
        nav.append(btn("قبلی", f"a:users:{page - 1}", "primary"))
    if (page + 1) * per_page < len(users):
        nav.append(btn("بعدی", f"a:users:{page + 1}", "primary"))
    rows = [nav] if nav else []
    rows.append(back("admin", f"{BACK} بازگشت به پنل"))
    edit(chat_id, message_id, "\n".join(lines), kb(*rows))


# ═════════════════════════ اجرای حمله ═════════════════════════
def start_attack(chat_id: int, message_id: int, uid: int, target: str, level: str, mode: str, duration: int) -> None:
    if user_attacks(uid) >= max_attacks(uid):
        edit(chat_id, message_id, "به سقف عملیات همزمان رسیده‌اید. ابتدا یکی را متوقف کنید.", kb(back()))
        return

    remaining = COOLDOWN - (time.time() - LAST_ATTACK.get(uid, 0))
    if remaining > 0 and not is_owner(uid):
        edit(chat_id, message_id,
             f"فاصله زمانی رعایت نشده است.\n<code>{remaining:.0f}</code> ثانیه دیگر تلاش کنید.", kb(back()))
        return

    if not is_premium(uid):
        if level != "weak":
            edit(chat_id, message_id, "این سطح مخصوص کاربران ویژه است.", kb(back()))
            return
        if mode != "SMS":
            edit(chat_id, message_id, "این نوع ارسال مخصوص کاربران ویژه است.", kb(back()))
            return
        if (store.quota_left(uid) or 0) <= 0:
            edit(chat_id, message_id,
                 "<b>سهمیه امروز تمام شد</b>\n\nسهمیه روزانه کاربران رایگان یک عملیات است. "
                 "برای سهمیه نامحدود به پشتیبانی پیام دهید.", kb(back()))
            return

    target = normalize_phone(target)
    if mode != "CALL" and store.is_blacklisted(target):
        edit(chat_id, message_id, blocked(target), kb(back()))
        return

    duration = max(MIN_DURATION, min(duration, MAX_DURATION))
    engine = Engine(target, mode, level, uid)
    ACTIVE[uid] = engine
    LAST_ATTACK[uid] = time.time()
    store.consume_quota(uid)
    pop_state(uid)

    stop_kb = kb([btn(f"{CROSS} توقف عملیات", f"stop:{uid}", "danger")])
    edit(chat_id, message_id, f"<b>{TYPING[0]}</b>", stop_kb)

    def animator() -> None:
        start = time.monotonic()
        tick = 0
        while not engine.finished.is_set():
            elapsed = time.monotonic() - start
            edit(chat_id, message_id, frame(engine, duration, elapsed, tick), stop_kb)
            tick += 1
            time.sleep(FRAME_INTERVAL)

    threading.Thread(target=animator, daemon=True).start()

    def runner() -> None:
        result = engine.run(duration)
        store.log_attack(uid, target, mode, level, duration,
                         result["sent"], result["failed"], result["limited"], result["calls"])
        ACTIVE.pop(uid, None)
        time.sleep(FRAME_INTERVAL)

        if result.get("blocked"):
            edit(chat_id, message_id, blocked(target), kb(back()))
            return

        if engine.abort_reason:
            reason = f"عملیات متوقف شد — {engine.abort_reason}"
        elif engine.stopped:
            reason = "عملیات توسط کاربر متوقف شد"
        else:
            reason = "عملیات به پایان رسید"
        edit(chat_id, message_id, report(result, duration, reason), kb(back()))

    threading.Thread(target=runner, daemon=True).start()


# ═════════════════════════ متن ═════════════════════════
@bot.message_handler(func=lambda _: True, content_types=["text"])
def on_text(message: types.Message) -> None:
    uid = message.from_user.id
    chat_id = message.chat.id
    store.touch_user(uid, message.from_user.username or "", message.from_user.first_name or "")

    if not gate(chat_id, uid):
        return

    state = peek_state(uid)
    text = (message.text or "").strip()

    if not state:
        send(chat_id, "برای شروع از /start استفاده کنید.", main_menu(is_owner(uid)))
        return

    step = state.get("step")

    if step == "target":
        if not is_valid_phone(text):
            send(chat_id, "شماره معتبر نیست. نمونه: <code>09123456789</code>")
            return
        state["target"] = normalize_phone(text)
        state["step"] = "duration"
        send(chat_id, ask_duration(state["target"]),
             duration_kb(state["target"], state["level"], state["mode"]))
        return

    if step == "duration":
        if not text.isdigit():
            send(chat_id, f"عددی بین {MIN_DURATION} و {MAX_DURATION} بفرستید.")
            return
        seconds = int(text)
        if not MIN_DURATION <= seconds <= MAX_DURATION:
            send(chat_id, f"مقدار باید بین {MIN_DURATION} و {MAX_DURATION} باشد.")
            return
        send(chat_id, confirm(state["target"], state["level"], state["mode"], seconds),
             confirm_kb(state["target"], state["level"], state["mode"], seconds))
        return

    if step == "bl_user":
        if not is_valid_phone(text):
            send(chat_id, "شماره معتبر نیست.")
            return
        phone = store.blacklist_add(text, uid, "user")
        pop_state(uid)
        send(chat_id, f"<code>{phone}</code> غیرفعال شد.", kb(back()))
        return

    if is_owner(uid):
        admin_text(chat_id, uid, step, text, state)


def admin_text(chat_id: int, uid: int, step: str, text: str, state: dict) -> None:
    if step == "broadcast":
        pop_state(uid)
        users = store.all_users()
        send(chat_id, f"ارسال به {len(users)} کاربر آغاز شد.")
        delivered = 0
        for item in users:
            if send(item["id"], f"<b>پیام مدیریت</b>\n\n{text}").get("ok"):
                delivered += 1
            time.sleep(0.04)
        send(chat_id, f"ارسال شد: {delivered} از {len(users)}")
        return

    if step == "dm_id":
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        state["to"] = int(text)
        state["step"] = "dm_text"
        send(chat_id, "متن پیام را بفرستید.")
        return

    if step == "dm_text":
        pop_state(uid)
        ok = send(int(state["to"]), f"<b>پیام مدیریت</b>\n\n{text}").get("ok")
        send(chat_id, "ارسال شد." if ok else "ارسال ناموفق بود.")
        return

    if step == "grant_id":
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        state["to"] = int(text)
        state["step"] = "grant_days"
        send(chat_id, "مدت اشتراک به روز. برای همیشگی عدد ۰ را بفرستید.")
        return

    if step == "grant_days":
        if not text.isdigit():
            send(chat_id, "عدد روز را بفرستید.")
            return
        target = int(state["to"])
        days = int(text)
        store.set_plan(target, days)
        pop_state(uid)
        send(chat_id, f"کاربر <code>{target}</code> اشتراک ویژه گرفت "
                      f"({'همیشگی' if days == 0 else f'{days} روز'}).")
        return

    if step == "revoke":
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        target = int(text)
        store.revoke_plan(target)
        pop_state(uid)
        send(chat_id, f"اشتراک کاربر <code>{target}</code> برداشته شد.")
        return

    if step in ("block", "unblock"):
        if not text.isdigit():
            send(chat_id, "شناسه معتبر نیست.")
            return
        target = int(text)
        store.set_blocked(target, step == "block")
        pop_state(uid)
        send(chat_id, f"کاربر <code>{target}</code> {'مسدود' if step == 'block' else 'آزاد'} شد.")
        return

    if step == "find":
        pop_state(uid)
        query = text.lstrip("@").lower()
        found = [u for u in store.all_users()
                 if str(u["id"]) == query or (u["username"] or "").lower() == query]
        if not found:
            send(chat_id, "کاربری یافت نشد.")
            return
        for item in found[:5]:
            send(chat_id, f"<code>{item['id']}</code>\nنام: {item['first_name'] or '—'}\n"
                          f"نام کاربری: @{item['username'] or '—'}\n"
                          f"وضعیت: {item.get('plan') or 'free'}\n"
                          f"حملات: {item['total_attacks']}\nارسال: {item['total_sent']:,}")
        return

    if step in ("bl_add", "bl_remove"):
        if not is_valid_phone(text):
            send(chat_id, "شماره معتبر نیست.")
            return
        pop_state(uid)
        if step == "bl_add":
            phone = store.blacklist_add(text, uid, "admin")
            send(chat_id, f"<code>{phone}</code> به فهرست اضافه شد.")
        else:
            phone = normalize_phone(text)
            ok = store.blacklist_remove(phone)
            send(chat_id, f"<code>{phone}</code> حذف شد." if ok else "این شماره در فهرست نبود.")
        return


# ═════════════════════════ سرور سلامت ═════════════════════════
START_TS = time.time()


def start_health_server() -> None:
    port = os.getenv("PORT")
    if not port:
        return

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps({"bot": BRAND, "status": "ok",
                               "uptime": int(time.time() - START_TS),
                               "endpoints": len(ALL_APIS), "active": len(ACTIVE)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("0.0.0.0", int(port)), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    log.info("health server on :%s", port)


def bootstrap() -> None:
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception:
        log.exception("delete_webhook failed")
    try:
        bot.set_my_commands([
            types.BotCommand("start", "منوی اصلی"),
            types.BotCommand("cancel", "توقف عملیات"),
            types.BotCommand("stats", "آمار کلی"),
            types.BotCommand("id", "نمایش شناسه من"),
        ])
    except Exception:
        log.exception("set_my_commands failed")


def main() -> None:
    log.info("%s starting │ owners=%s │ channels=%s │ endpoints=%s",
             BRAND, OWNER_IDS, FORCE_CHANNELS, len(ALL_APIS))
    threading.Thread(target=purge_loop, daemon=True).start()
    start_health_server()
    bootstrap()
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=25,
                                 allowed_updates=["message", "callback_query"])
        except Exception:
            log.exception("polling crashed, retrying in 5s")
            time.sleep(5)


if __name__ == "__main__":
    main()
