#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ᴘ.ʏ ʙᴏᴍʙᴇʀ — BOT"""

from __future__ import annotations

import html, json, logging, os, secrets, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests
import telebot
from telebot import types

from core import (
    ALL_APIS, BOT_TOKEN, BRAND, CALL_APIS, COOLDOWN, COUNT_PRESETS, DURATION_PRESETS,
    Engine, FORCE_CHANNELS, Health, LEVELS, LEVEL_ORDER, MAX_ATTACKS_PER_OWNER,
    MAX_ATTACKS_PER_USER, MAX_COUNT, MAX_DURATION, MAX_ROUNDS, METHODS, METHOD_ORDER,
    MIN_DURATION, MODES, OPERATORS, OWNER_IDS, PROXIES, ROUND_PRESETS, SMS_APIS, VERSION,
    is_valid_phone, jalali_pretty, jalali_str, jalali_to_timestamp, lookup_number,
    normalize_phone, probe_sample, random_number, rss_mb, start_job_loop, store,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s │ %(levelname)-7s │ %(name)s │ %(message)s")
log = logging.getLogger("pybomber.bot")

if not BOT_TOKEN:
    raise SystemExit("BOT_TOKEN تنظیم نشده است.")

API_ROOT = f"https://api.telegram.org/bot{BOT_TOKEN}"
bot = telebot.TeleBot(BOT_TOKEN, parse_mode="HTML", disable_web_page_preview=True)

STATE, ACTIVE, LAST, JCACHE = {}, {}, {}, {}
LOCK = threading.Lock()
JOIN_TTL, STATE_TTL = 30, 1800

LOAD = ["𝙿.𝚈 𝙱𝙾𝙼𝙱𝙴𝚁 •", "𝙿.𝚈 𝙱𝙾𝙼𝙱𝙴𝚁 ••", "𝙿.𝚈 𝙱𝙾𝙼𝙱𝙴𝚁 •••"]
DOTS = ["...", "..", "."]

SEP = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
ARROW, CHECK, CROSS, DOT = "➜", "✓", "✕", "•"
LIM, ACC, ETA, SPD = "≡", "≃", "≈", "∿"
BACK_LABEL = "➜ بـازگـشـت"
UNLOCK, LOCKED = "🔓", "🔒"


def esc(v):
    return html.escape(str(v or ""), quote=False)


def btn(t, d, s=None):
    i = {"text": t, "callback_data": d}
    if s:
        i["style"] = s
    return i


def btn_url(t, u, s=None):
    i = {"text": t, "url": u}
    if s:
        i["style"] = s
    return i


def kb(*rows):
    return {"inline_keyboard": [list(r) for r in rows if r]}


def back(d="home", l=BACK_LABEL):
    return [btn(l, d, "danger")]


def bar(e, t, w=10):
    r = min(1.0, e / max(t, 1))
    f = int(r * w)
    return "▰" * f + "▱" * (w - f)


def mmss(s):
    s = max(0, int(s))
    return f"{s // 60:02d}:{s % 60:02d}"


def hhmmss(s):
    s = max(0, int(s))
    return f"{s // 3600:02d}:{(s % 3600) // 60:02d}:{s % 60:02d}"


def enc(k):
    return json.dumps(k, ensure_ascii=False) if k else None


def plan_of(uid):
    return "owner" if uid in OWNER_IDS else store.plan(uid)


def premium(uid):
    return plan_of(uid) in ("premium", "owner")


def status_line(uid):
    p = plan_of(uid)
    if p == "owner":
        return "مالک"
    if p == "premium":
        u = store.plan_until(uid)
        return f"ویژه {DOT} {max(0, u - int(time.time())) // 86400} روز مانده" if u else "ویژه"
    return f"رایگان {DOT} سهمیه {store.quota(uid)}"


def locked_lv(key):
    return store.get_set(f"lk_lv_{key}", "0") == "1"


def locked_md(key):
    return store.get_set(f"lk_md_{key}", "0") == "1"


def locked_mt(key):
    return store.get_set(f"lk_mt_{key}", "0") == "1"


class Ans:
    def __init__(self, cbid):
        self.id = cbid
        self.done = False

    def say(self, text="", alert=False):
        if self.done:
            return
        self.done = True
        answer(self.id, text, alert)


# ── متن‌ها ──
def welcome(name, uid, mention):
    return (
        f"<b>پی.وای بمبر │ {BRAND}</b>\nورژن : <b>{VERSION}</b>\n\n"
        "— بزرگترین انجین ارسال انبوه [ OTC ] پیامک [ SMS ] و تماس [ CALL ] ایرانی و بین‌المللی\n\n"
        "— قابلیت‌ها\n\n"
        "- بیش از ۶۰۰ سرویس پیامکی و ۹۰ سرویس تماسی\n"
        "- استخر ۱۰ هزارتایی آی‌پی با تست سلامت پیش از حمله\n"
        "- چهار روش حمله : بی‌وقفه، زمان‌دار، تعدادی، دوره‌ای\n"
        "- سه سطح قدرت و سه حالت ارسال\n"
        "- زمان‌بندی با تاریخ شمسی\n"
        "- شماره‌یاب، شماره‌ساز و بررسی غیرفعال بودن\n"
        "- گزارش زنده، آمار کامل و پشتیبانی\n\n"
        f"{DOT} کاربر: {mention}\n{DOT} شناسه: <code>{uid}</code>\n"
        f"{DOT} وضعیت: {status_line(uid)}\n"
        f"{DOT} سرویس پیامکی: {len(SMS_APIS):,}\n{DOT} سرویس تماسی: {len(CALL_APIS):,}"
    )


def main_menu(owner):
    rows = [
        [btn("شروع حمله", "attack", "success")],
        [btn("آمار من", "me", "primary"), btn("ابزارها", "tools", "primary")],
        [btn("تنظیمات", "cfg", "primary"), btn("غیرفعال‌سازی شماره", "bl", "danger")],
        [btn("پشتیبانی", "support", "primary"), btn("راهنما", "help", "primary")],
        [btn("اشتراک", "plan", "primary")],
    ]
    if owner:
        rows.append([btn("پنل مالک", "admin", "danger")])
    return kb(*rows)


def tools_menu():
    rows = [
        [btn("شماره‌یاب", "tl:look", "success")],
        [btn("شماره‌ساز تصادفی", "tl:rand", "primary")],
        [btn("بررسی غیرفعال بودن", "tl:chk", "primary")],
        [btn("فرمت‌های شماره", "tl:fmt", "primary")],
        back(),
    ]
    return kb(*rows)


def tools_text():
    return ("<b>ابزارها</b>\n" + SEP +
            "\n\n• شماره‌یاب — اپراتور، استان تقریبی و فرمت‌های معتبر\n"
            "• شماره‌ساز — تولید شماره تصادفی بر اساس اپراتور\n"
            "• بررسی غیرفعال بودن — جستجو در فهرست غیرفعال\n"
            "• فرمت‌ها — تبدیل یک شماره به همه شکل‌های استاندارد")


def force_join(m):
    ch = "\n".join(f"{DOT} @{esc(c)}" for c in m)
    return f"<b>عضویت اجباری</b>\n{SEP}\n\nابتدا در کانال‌های زیر عضو شوید:\n\n{ch}\n\nسپس «عضو شدم» را بزنید {ARROW}"


def force_join_kb(m):
    rows = [[btn_url(f"@{c}", f"https://t.me/{c}", "primary")] for c in m]
    rows.append([btn(f"{CHECK} عضو شدم", "check_join", "success")])
    return kb(*rows)


def level_menu(uid):
    p = premium(uid)
    rows = []
    for k in LEVEL_ORDER:
        c = LEVELS[k]
        sp = f"{int(c['rate'])} درخواست در ثانیه" if c["rate"] else "بدون محدودیت نرخ"
        if locked_lv(k):
            rows.append([btn(f"{c['label']} {LOCKED} — {sp}", f"lv:{k}", "danger")])
        else:
            rows.append([btn(f"{c['label']} {UNLOCK if p else LOCKED} — {sp}", f"lv:{k}", "primary")])
    rows.append(back())
    return kb(*rows)


def mode_menu(uid):
    p = premium(uid)
    rows = []
    for k, l in MODES.items():
        if locked_md(k):
            rows.append([btn(f"{l} {LOCKED}", f"md:{k}", "danger")])
        else:
            rows.append([btn(f"{l} {UNLOCK if (p or k == 'SMS') else LOCKED}", f"md:{k}", "primary")])
    rows.append(back("attack", "➜ بـازگـشـت به سطح"))
    return kb(*rows)


def ask_target(lv, md):
    return (f"– سطح : {LEVELS[lv]['label']}\n– نوع : {MODES[md]}\n\n"
            "لطفا شماره مورد نظر خود «هدف» را ارسال کنید :\n\n"
            f"{DOT} 09123456789\n{DOT} 9123456789\n{DOT} +989123456789")


def ask_method(t, p):
    rows = []
    for k in METHOD_ORDER:
        lock = locked_mt(k)
        if lock:
            rows.append([btn(f"{METHODS[k]} {LOCKED}", f"mth:{k}", "danger")])
        elif k in ("i", "r") and not p:
            rows.append([btn(f"{METHODS[k]} {LOCKED}", f"mth:{k}", "primary")])
        else:
            rows.append([btn(METHODS[k], f"mth:{k}", "primary")])
    rows.append(back("attack", "➜ بـازگـشـت به نوع"))
    return (f"<b>روش حمله</b>\n{SEP}\nهدف: <code>{t}</code>\n\nروش ارسال را انتخاب کنید:\n\n"
            f"{DOT} بی‌وقفه — تا توقف دستی ادامه دارد\n"
            f"{DOT} زمان‌دار — پس از پایان مدت می‌ایستد\n"
            f"{DOT} تعدادی — پس از تحویل تعداد مشخص می‌ایستد\n"
            f"{DOT} دوره‌ای — هر دوره یک بار به همه سرویس‌ها"), kb(*rows)


def ask_count(t, sch):
    ch = [btn(str(n), f"cn:{n}", "primary") for n in COUNT_PRESETS]
    rows = [ch[i:i + 3] for i in range(0, len(ch), 3)]
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    h = "<b>زمان‌بندی</b> — تعداد پیامک" if sch else "<b>تعداد پیامک</b>"
    return (f"{h}\n{SEP}\nهدف: <code>{t}</code>\n\n"
            f"عملیات دقیقا پس از تحویل این تعداد پیامک متوقف می‌شود. سقف: {MAX_COUNT}"), kb(*rows)


def ask_duration(t, sch):
    ch = [btn(f"{s} ثانیه" if s < 60 else f"{s // 60} دقیقه", f"dr:{s}", "primary") for s in DURATION_PRESETS]
    rows = [ch[i:i + 3] for i in range(0, len(ch), 3)]
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    h = "<b>زمان‌بندی</b> — مدت" if sch else "<b>مدت زمان</b>"
    return (f"{h}\n{SEP}\nهدف: <code>{t}</code>\n\n"
            f"عددی بین {MIN_DURATION} تا {MAX_DURATION} ثانیه بفرستید یا بازه آماده را انتخاب کنید."), kb(*rows)


def ask_rounds(t, sch):
    ch = [btn(str(n), f"rd:{n}", "primary") for n in ROUND_PRESETS]
    rows = [ch[i:i + 3] for i in range(0, len(ch), 3)]
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    h = "<b>زمان‌بندی</b> — تعداد دوره" if sch else "<b>تعداد دوره</b>"
    return (f"{h}\n{SEP}\nهدف: <code>{t}</code>\n\n"
            f"در هر دوره به تمام سرویس‌ها یک درخواست زده می‌شود. سقف: {MAX_ROUNDS}"), kb(*rows)


def confirm(t, lv, md, kind, val):
    a = {"c": f"{val} پیامک", "t": mmss(val), "r": f"{val} دوره", "i": "بی‌نهایت"}[kind]
    rows = [[btn(f"{CHECK} تایید و شروع", f"go:{kind}:{val}", "success")]]
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    return (f"<b>بازبینی نهایی</b>\n{SEP}\n{DOT} هدف: <code>{t}</code>\n"
            f"{DOT} سطح: <b>{LEVELS[lv]['label']}</b>\n{DOT} نوع: <b>{MODES[md]}</b>\n"
            f"{DOT} روش: <b>{METHODS[kind]}</b>\n{DOT} مقدار: <b>{a}</b>\n"
            f"{SEP}\nدر صورت تایید، عملیات آغاز می‌شود {ARROW}"), kb(*rows)


def date_menu():
    rows = [[btn(jalali_pretty(jalali_str(d)), f"sd:{jalali_str(d)}", "primary")] for d in range(4)]
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    return kb(*rows)


def hour_menu():
    rows = [[btn(f"{h:02d}", f"sh:{h}", "primary") for h in range(s, s + 6)] for s in range(0, 24, 6)]
    rows.append(back("schd", "➜ بـازگـشـت به تاریخ"))
    return kb(*rows)


def minute_menu():
    rows = [[btn(m, f"sm:{m}", "primary") for m in ("00", "15", "30", "45")]]
    rows.append(back("shb", "➜ بـازگـشـت به ساعت"))
    return kb(*rows)


def live_frame(e, s, i):
    if e.phase == "probe":
        return (f"تـست سـلامـت سـرویـس‌هـا{DOTS[i % 3]}\n\n"
                f"{DOT} شماره مورد نظر : <code>{s['target']}</code>\n"
                f"{DOT} نمونه‌های زنده جلوی صف قرار می‌گیرند\n\n"
                "لطفا صبر کنید، سپس حمله خودکار آغاز می‌شود.")
    names = list(e.last_names)
    n = names[i % len(names)] if names else "سرویس"
    m = s["method"]
    if m == "c":
        clock, prog = f"{s['sent']} / {s['amount']}", bar(s["sent"], s["amount"] or 1)
        eta = max(0, (s["amount"] - s["sent"]) / max(s["rps"], 0.3))
    elif m == "r":
        clock = f"دوره {s['round_now']} / {s['rounds']}"
        prog = bar(s["round_now"], s["rounds"] or 1)
        eta = 0
    elif m == "t":
        tot = s["duration"] or 1
        clock, prog, eta = f"{mmss(s['elapsed'])} / {mmss(tot)}", bar(s["elapsed"], tot), max(0, tot - s["elapsed"])
    else:
        clock, prog, eta = mmss(s["elapsed"]), bar(s["elapsed"], max(s["elapsed"], 1)), 0
    return (f"درحـال حـمـله{DOTS[i % 3]} [{n}]\n\n"
            f"{DOT} شماره مورد نظر : <code>{s['target']}</code>\n{DOT} زمان : {clock}\n{prog}\n\n"
            f"– گـزارش زنـده\n{CHECK} پیامک تحویل‌شده : {s['sent']:,}\n"
            f"{CROSS} ناموفق : {s['failed']:,}\n{LIM} محدود شده : {s['limited']:,}\n"
            f"{ACC} دقت تقریبی : {s['accuracy']:.0f}%\n"
            f"{ETA} زمان باقی مانده تقریبی : {hhmmss(eta)}\n{SPD} سرعت : {s['rps']:.1f} برثانیه")


def report(d, reason):
    a = {"c": f"{d['sent']} از {d['amount']} پیامک", "t": mmss(d.get("duration") or 0),
         "r": f"{d['round_now']} از {d['rounds']} دوره", "i": mmss(d.get("elapsed") or 0)}[d["method"]]
    return (f"<b>{reason}</b>\n{SEP}\n{DOT} هدف: <code>{d['target']}</code>\n"
            f"{DOT} سطح: <b>{LEVELS[d['level']]['label']}</b>\n{DOT} نوع: <b>{MODES[d['mode']]}</b>\n"
            f"{DOT} روش: <b>{METHODS[d['method']]}</b>\n{DOT} مقدار: <b>{a}</b>\n{SEP}\n"
            f"{CHECK} موفق: {d['sent']:,}\n{CROSS} ناموفق: {d['failed']:,}\n"
            f"{LIM} محدودشده: {d['limited']:,}\n{ACC} دقت: {d['accuracy']:.0f}%\n"
            f"{SPD} میانگین: {d['rps']:.1f} برثانیه")


def blocked(t):
    return (f"<b>شماره غیرفعال است</b>\n{SEP}\n<code>{normalize_phone(t)}</code> "
            "در فهرست غیرفعال‌ها ثبت شده است.\n\nحالت تماس روی این شماره کار می‌کند.")


def my_stats(uid):
    u = store.user(uid) or {}
    t = store.user_totals(uid)
    hist = store.user_attacks(uid)
    jobs = store.user_jobs(uid)
    lines = ["<b>آمـار مـن</b>", SEP,
             f"{DOT} کاربر: {esc(u.get('first_name') or '—')}",
             f"{DOT} وضعیت: {status_line(uid)}",
             f"{DOT} حملات: {t['c']:,} │ {CHECK} {t['s']:,} │ {CROSS} {t['f']:,} │ {LIM} {t['l']:,}",
             f"{DOT} تماس: {t['cl']:,}", SEP, "<b>آخـریـن عـمـلـیـات</b>"]
    lines += [f"{DOT} <code>{esc(i['target'])}</code> │ {esc(i.get('method','—'))} │ "
              f"{CHECK} {i.get('sent',0):,} │ {CROSS} {i.get('failed',0):,}"
              for i in hist] or ["هنوز عملیاتی ثبت نشده است."]

    rows = []
    if jobs:
        lines += [SEP, "<b>زمـان‌بنـدی‌هـا</b>"]
        for j in jobs:
            lines.append(f"{DOT} <code>{esc(j['target'])}</code> │ "
                         f"{time.strftime('%m-%d %H:%M', time.localtime(j['run_at']))} │ {esc(j['status'])}")
            if j["status"] == "pending":
                rows.append([btn(f"لغو {j['target']}", f"jc:{j['id']}", "danger")])
    rows.append(back())
    return "\n".join(lines), kb(*rows)


def cfg_menu(uid):
    on = store.get_set("health_pre", "0") == "1"
    rows = [[btn(f"تست سلامت آی‌پی {CHECK if on else CROSS}", "cfg_health",
                 "success" if on else "danger")]]
    rows.append(back())
    return ("<b>تنظیمات</b>\n" + SEP +
            "\n\nبا روشن بودن این گزینه، پیش از هر حمله نمونه‌ای از سرویس‌ها واقعا "
            "پروب می‌شوند، سالم‌ها جلوی صف قرار می‌گیرند و امتیازشان ذخیره می‌شود.\n\n"
            f"وضعیت فعلی: {'روشن' if on else 'خاموش'}\n"
            f"پروکسی زنده: {PROXIES.alive()} از {len(PROXIES)}"), kb(*rows)


def plan_text(uid):
    p = plan_of(uid)
    if p == "owner":
        return f"<b>اشتراک شما :</b>\n{SEP}\nوضعیت : مالک\nاعتبار : همیشگی\nسهمیه روزانه : نامحدود"
    if p == "premium":
        un = store.plan_until(uid)
        return (f"<b>اشتراک شما :</b>\n{SEP}\nوضعیت : ویژه\n"
                f"اعتبار : {'همیشگی' if not un else time.strftime('%Y-%m-%d', time.localtime(un))}\n"
                "سهمیه روزانه : نامحدود")
    return (f"<b>اشتراک شما :</b>\n{SEP}\nوضعیت : رایگان\nاعتبار : —\n"
            f"سهمیه روزانه : {store.quota(uid)}\n\n«برای خرید اشتراک ویژه با پشتیبانی در تماس باشید.»")


def help_text():
    return (f"<b>راهنما</b>\n{SEP}\n<b>سطوح</b>\n{DOT} ضعیف — ۳۰ درخواست در ثانیه\n"
            f"{DOT} معمولی — ۱۵۰ درخواست در ثانیه\n{DOT} ویژه — بدون محدودیت نرخ\n\n"
            f"<b>نوع</b>\n{DOT} {MODES['SMS']}\n{DOT} {MODES['CALL']}\n{DOT} {MODES['NUCLEAR']}\n\n"
            f"<b>روش</b>\n{DOT} بی‌وقفه — تا توقف دستی\n{DOT} زمان‌دار — تا پایان مدت\n"
            f"{DOT} تعدادی — تا تحویل تعداد مشخص\n{DOT} دوره‌ای — دوره به دوره روی همه سرویس‌ها\n\n"
            f"<b>نتیجه‌ها</b>\n{DOT} موفق — پذیرفته‌شده\n{DOT} محدودشده — نرخ بسته شده\n"
            f"{DOT} ناموفق — رد یا خطای شبکه\n\n"
            f"<b>ابزارها</b>\nشماره‌یاب، شماره‌ساز، بررسی غیرفعال بودن و فرمت‌های شماره در منوی ابزارها.\n\n"
            f"<b>دستورها</b>\n{DOT} /start\n{DOT} /cancel\n{DOT} /stats\n{DOT} /id")


def support_text():
    return ("لطفا پیام خود را برای پشتیبانی درقالب متن / رسانه ارسال کنید :\n\n"
            f"{DOT} متن، عکس، ویدیو و فایل پذیرفته می‌شود\n{DOT} پاسخ در همین ربات می‌آید")


def admin_menu():
    bl = "روشن" if store.get_set("allow_bl", "0") == "1" else "خاموش"
    sp = "روشن" if store.get_set("support_on", "1") == "1" else "خاموش"
    rows = [
        [btn("پیام همگانی (کپی)", "a:bcc", "primary"), btn("پیام همگانی (فوروارد)", "a:bcf", "primary")],
        [btn("حذف آخرین همگانی", "a:bcdel", "danger")],
        [btn("پیام به کاربر", "a:dm", "primary")],
        [btn("دادن اشتراک", "a:grant", "success"), btn("گرفتن اشتراک", "a:revoke", "danger")],
        [btn("مسدودسازی", "a:block", "danger"), btn("رفع مسدودی", "a:unblock", "success")],
        [btn("آمار تفصیلی", "a:stats", "primary"), btn("پایش زنده", "a:monitor", "danger")],
        [btn("فهرست کاربران", "a:users:0", "primary"), btn("جستجوی کاربر", "a:find", "primary")],
        [btn("فهرست غیرفعال", "a:bl", "danger"), btn("سلامت سرویس‌ها", "a:health", "primary")],
        [btn("تست سلامت آی‌پی", "a:test", "success"), btn("دسترسی‌ها", "a:acc", "danger")],
        [btn(f"غیرفعال‌سازی کاربران: {bl}", "a:tog_bl", "primary"),
         btn(f"پشتیبانی: {sp}", "a:tog_sup", "primary")],
        [btn("تنظیمات", "a:set", "primary"), btn("نسخه پشتیبان", "a:backup", "success")],
        back(),
    ]
    return kb(*rows)


def access_menu():
    rows = []
    for k in LEVEL_ORDER:
        on = locked_lv(k)
        rows.append([btn(f"سطح {LEVELS[k]['label']} : {'بسته' if on else 'باز'}",
                         f"a:lk_lv:{k}", "danger" if on else "success")])
    for k in MODES:
        on = locked_md(k)
        rows.append([btn(f"نوع {MODES[k]} : {'بسته' if on else 'باز'}",
                         f"a:lk_md:{k}", "danger" if on else "success")])
    for k in METHOD_ORDER:
        on = locked_mt(k)
        rows.append([btn(f"روش {METHODS[k]} : {'بسته' if on else 'باز'}",
                         f"a:lk_mt:{k}", "danger" if on else "success")])
    rows.append(back("admin", "➜ بـازگـشـت به پنل"))
    return kb(*rows)


def access_text():
    return ("<b>دسترسی‌ها</b>\n" + SEP +
            "\n\nهر مورد را می‌توانی ببندی یا باز کنی. مورد بسته برای همه — حتی ویژه — "
            "با قفل قرمز نمایش داده می‌شود و انتخابش پیام خطا می‌دهد.")


def bl_panel(items):
    lines = ["<b>فهرست غیرفعال</b>", SEP]
    lines += [f"{DOT} <code>{esc(i['phone'])}</code> │ <code>{i['added_by']}</code>" for i in items] or ["خالی است."]
    return "\n".join(lines)


def health_panel(best, worst):
    lines = ["<b>سلامت سرویس‌ها</b>", SEP, "<b>سالم‌ترین</b>"]
    lines += [f"{DOT} {r['score']:+d} │ {esc(r['key'])}" for r in best] or ["داده‌ای نیست."]
    lines += [SEP, "<b>ضعیف‌ترین</b>"]
    lines += [f"{DOT} {r['score']:+d} │ {esc(r['key'])}" for r in worst] or ["داده‌ای نیست."]
    return "\n".join(lines)


def settings_text():
    v = {"سرویس کل": f"{len(ALL_APIS):,}", "سرویس پیامکی": f"{len(SMS_APIS):,}",
         "سرویس تماسی": f"{len(CALL_APIS):,}", "سقف مدت": f"{MAX_DURATION} ثانیه",
         "سقف تعداد": MAX_COUNT, "سقف دوره": MAX_ROUNDS, "فاصله حملات": f"{COOLDOWN} ثانیه",
         "سهمیه رایگان": "۱ روزانه", "مالکان": "، ".join(map(str, OWNER_IDS)),
         "کانال‌ها": "، ".join(FORCE_CHANNELS) or "—"}
    return "<b>تنظیمات</b>\n" + SEP + "\n" + "\n".join(f"{DOT} {k}: {esc(v_)}" for k, v_ in v.items())


# ── لایه تلگرام ──
def _call(m, **p):
    try:
        return requests.post(f"{API_ROOT}/{m}", json=p, timeout=30).json()
    except requests.RequestException as e:
        log.warning("%s: %s", m, e)
        return {"ok": False}


def send(cid, text, k=None):
    p = {"chat_id": cid, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True}
    m = enc(k)
    if m:
        p["reply_markup"] = m
    return _call("sendMessage", **p)


def edit(cid, mid, text, k=None):
    p = {"chat_id": cid, "message_id": mid, "text": text, "parse_mode": "HTML"}
    m = enc(k)
    if m:
        p["reply_markup"] = m
    return _call("editMessageText", **p)


def copy_to(cid, fcid, mid, k=None):
    p = {"chat_id": cid, "from_chat_id": fcid, "message_id": mid}
    m = enc(k)
    if m:
        p["reply_markup"] = m
    return _call("copyMessage", **p)


def fwd_to(cid, fcid, mid):
    return _call("forwardMessage", chat_id=cid, from_chat_id=fcid, message_id=mid)


def answer(cid, t="", alert=False):
    if not cid:
        return {"ok": False}
    return _call("answerCallbackQuery", callback_query_id=cid, text=t, show_alert=alert)


# ── دسترسی ──
def is_owner(uid):
    return uid in OWNER_IDS


def joined(uid, ch):
    try:
        r = requests.get(f"{API_ROOT}/getChatMember",
                         params={"chat_id": f"@{ch}", "user_id": uid}, timeout=10).json()
        return bool(r.get("ok")) and r["result"]["status"] in ("member", "administrator", "creator")
    except requests.RequestException:
        return False


def missing(uid):
    if is_owner(uid) or not FORCE_CHANNELS:
        return []
    c = JCACHE.get(uid)
    if c and time.time() - c[0] < JOIN_TTL:
        return [] if c[1] else list(FORCE_CHANNELS)
    m = [ch for ch in FORCE_CHANNELS if not joined(uid, ch)]
    JCACHE[uid] = (time.time(), not m)
    return m


def gate(cid, uid):
    m = missing(uid)
    if m:
        send(cid, force_join(m), force_join_kb(m))
        return False
    u = store.user(uid)
    if u and u["is_blocked"] and not is_owner(uid):
        send(cid, "<b>دسترسی مسدود است</b>")
        return False
    return True


# ── وضعیت ──
def set_state(uid, **kw):
    with LOCK:
        STATE[uid] = {"ts": time.time(), **kw}


def merge(uid, **up):
    with LOCK:
        cur = dict(STATE.get(uid) or {})
        cur.update(up)
        cur["ts"] = time.time()
        STATE[uid] = cur


def pop(uid):
    with LOCK:
        return STATE.pop(uid, None)


def peek(uid):
    with LOCK:
        c = STATE.get(uid)
        return dict(c) if c else None


def purge():
    while True:
        time.sleep(120)
        cut = time.time() - STATE_TTL
        with LOCK:
            for k in [k for k, v in STATE.items() if v["ts"] < cut]:
                STATE.pop(k, None)


def running(uid):
    with LOCK:
        return sum(1 for e in ACTIVE.values() if e.uid == uid and not e.stopped)


def max_run(uid):
    if is_owner(uid):
        return MAX_ATTACKS_PER_OWNER
    return MAX_ATTACKS_PER_USER * (2 if store.plan(uid) == "premium" else 1)


def home(cid, mid, uid):
    pop(uid)
    u = store.user(uid) or {}
    n = esc(u.get("first_name") or "کاربر")
    edit(cid, mid, welcome(n, uid, f'<a href="tg://user?id={uid}">{n}</a>'), main_menu(is_owner(uid)))


# ── دستورها ──
@bot.message_handler(commands=["start"])
def cmd_start(m: types.Message):
    uid = m.from_user.id
    store.touch(uid, m.from_user.username or "", m.from_user.first_name or "")
    if not gate(m.chat.id, uid):
        return
    n = esc(m.from_user.first_name or "کاربر")
    send(m.chat.id, welcome(n, uid, f'<a href="tg://user?id={uid}">{n}</a>'), main_menu(is_owner(uid)))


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
        send(m.chat.id, *my_stats(m.from_user.id))


@bot.message_handler(commands=["cancel"])
def cmd_cancel(m: types.Message):
    uid = m.from_user.id
    with LOCK:
        act = [e for e in ACTIVE.values() if e.uid == uid and not e.stopped]
    if not act:
        send(m.chat.id, "عملیات فعالی ندارید.")
        return
    for e in act:
        e.stop("درخواست کاربر")
    send(m.chat.id, f"{len(act)} عملیات در حال توقف است.")


@bot.message_handler(commands=["diag"])
def cmd_diag(m: types.Message):
    if not is_owner(m.from_user.id):
        return
    cid = m.chat.id
    send(cid, f"<b>در حال تست ۱۲ سرویس</b>\n{DOT} رم: {rss_mb()} مگابایت")

    def runner():
        rows = probe_sample(12)
        lines = [f"<b>نتیجه تست</b>\n{SEP}",
                 f"{DOT} سرویس کل: {len(ALL_APIS):,}",
                 f"{DOT} سرویس تماسی: {len(CALL_APIS):,}",
                 f"{DOT} پروکسی زنده: {PROXIES.alive()}",
                 f"{DOT} رم: {rss_mb()} مگابایت", SEP]
        for n, code, res in rows:
            lines.append(f"{DOT} {esc(n)} │ <code>{code}</code> │ {res}")
        send(cid, "\n".join(lines))

    threading.Thread(target=runner, daemon=True).start()


# ── روتر ──
@bot.callback_query_handler(func=lambda _: True)
def on_cb(cb: types.CallbackQuery):
    uid = cb.from_user.id
    cid, mid, data = cb.message.chat.id, cb.message.message_id, cb.data or ""
    a = Ans(cb.id)
    store.touch(uid, cb.from_user.username or "", cb.from_user.first_name or "")

    m = missing(uid)
    if m:
        a.say("ابتدا در کانال‌ها عضو شوید.", True)
        edit(cid, mid, force_join(m), force_join_kb(m))
        return
    u = store.user(uid)
    if u and u["is_blocked"] and not is_owner(uid):
        a.say("دسترسی شما مسدود است.", True)
        return

    try:
        route(cid, mid, uid, data, a)
    except Exception:
        log.exception("cb %s", data)
        edit(cid, mid, "خطایی رخ داد. دوباره تلاش کنید.", kb(back()))
    finally:
        a.say()


def route(cid, mid, uid, data, a):
    st = peek(uid) or {}

    if data == "home":
        home(cid, mid, uid)
    elif data == "admin":
        if not is_owner(uid):
            a.say("دسترسی ندارید.", True)
            return
        edit(cid, mid, "<b>پنل مالک</b>", admin_menu())
    elif data == "check_join":
        JCACHE.pop(uid, None)
        m = missing(uid)
        if m:
            edit(cid, mid, force_join(m), force_join_kb(m))
        else:
            edit(cid, mid, f"{CHECK} عضویت تایید شد. /start را بزنید.")
    elif data == "attack":
        set_state(uid, step="level")
        edit(cid, mid, "لطفا سطح بمبر را انتخاب کنید :", level_menu(uid))
    elif data.startswith("lv:"):
        lv = data.split(":", 1)[1]
        if locked_lv(lv):
            a.say("این سطح توسط مالک بسته شده است.", True)
            return
        if not premium(uid) and lv != "weak":
            a.say("این سطح مخصوص نسخه ویژه است.", True)
            return
        merge(uid, step="mode", level=lv)
        edit(cid, mid, "لطفا نوع بمبر را انتخاب کنید :", mode_menu(uid))
    elif data.startswith("md:"):
        md = data.split(":", 1)[1]
        if locked_md(md):
            a.say("این نوع توسط مالک بسته شده است.", True)
            return
        lv = st.get("level", "weak")
        if not premium(uid) and md != "SMS":
            a.say("این نوع مخصوص نسخه ویژه است.", True)
            return
        merge(uid, step="target", level=lv, mode=md)
        edit(cid, mid, ask_target(lv, md), kb(back("attack", "➜ بـازگـشـت به نوع")))
    elif data == "mthb":
        merge(uid, step="method", sched=False, kind=None)
        edit(cid, mid, *ask_method(st["target"], premium(uid)))
    elif data.startswith("mth:"):
        k = data.split(":", 1)[1]
        if locked_mt(k):
            a.say("این روش توسط مالک بسته شده است.", True)
            return
        if k in ("i", "r") and not premium(uid):
            a.say("این روش مخصوص نسخه ویژه است.", True)
            return
        if k == "i":
            merge(uid, step="confirm", kind="i", value=0)
            edit(cid, mid, *confirm(st["target"], st["level"], st["mode"], "i", 0))
        elif k == "t":
            merge(uid, step="duration", kind="t", sched=False)
            edit(cid, mid, *ask_duration(st["target"], False))
        elif k == "c":
            merge(uid, step="count", kind="c", sched=False)
            edit(cid, mid, *ask_count(st["target"], False))
        else:
            merge(uid, step="rounds", kind="r", sched=False)
            edit(cid, mid, *ask_rounds(st["target"], False))
    elif data.startswith("cn:"):
        merge(uid, kind="c", value=int(data.split(":", 1)[1]))
        finish_value(cid, mid, uid)
    elif data.startswith("dr:"):
        merge(uid, kind="t", value=int(data.split(":", 1)[1]))
        finish_value(cid, mid, uid)
    elif data.startswith("rd:"):
        merge(uid, kind="r", value=int(data.split(":", 1)[1]))
        finish_value(cid, mid, uid)
    elif data == "schd":
        edit(cid, mid, "<b>تاریخ اجرا را انتخاب کنید</b>", date_menu())
    elif data.startswith("sd:"):
        j = data.split(":", 1)[1]
        merge(uid, jdate=j, step="hour")
        edit(cid, mid, f"<b>ساعت اجرا</b> — {jalali_pretty(j)}", hour_menu())
    elif data == "shb":
        edit(cid, mid, f"<b>ساعت اجرا</b> — {jalali_pretty(st['jdate'])}", hour_menu())
    elif data.startswith("sh:"):
        h = int(data.split(":", 1)[1])
        merge(uid, hour=h, step="minute")
        edit(cid, mid, f"<b>دقیقه اجرا</b> — {jalali_pretty(st['jdate'])} ساعت {h:02d}", minute_menu())
    elif data.startswith("sm:"):
        create_job(cid, mid, uid, st, int(data.split(":", 1)[1]))
    elif data.startswith("go:"):
        _, kind, val = data.split(":")
        launch(cid, mid, uid, st.get("target"), st.get("level"), st.get("mode"), kind, int(val))
    elif data.startswith("stop:"):
        with LOCK:
            e = ACTIVE.get(data.split(":", 1)[1])
        if e and not e.stopped:
            e.stop("درخواست کاربر")
            edit(cid, mid, "در حال توقف...", kb())
        else:
            edit(cid, mid, "عملیات فعالی وجود ندارد.", kb(back()))
    elif data == "me":
        body, k = my_stats(uid)
        edit(cid, mid, body, k)
    elif data.startswith("jc:"):
        n = store.del_job(int(data.split(":", 1)[1]), uid)
        body, k = my_stats(uid)
        edit(cid, mid, (f"{CHECK} زمان‌بندی لغو شد.\n\n" if n else "") + body, k)
    elif data == "cfg":
        edit(cid, mid, *cfg_menu(uid))
    elif data == "cfg_health":
        store.set_set("health_pre", "0" if store.get_set("health_pre", "0") == "1" else "1")
        edit(cid, mid, *cfg_menu(uid))
    elif data == "plan":
        edit(cid, mid, plan_text(uid), kb(back()))
    elif data == "help":
        edit(cid, mid, help_text(), kb(back()))
    elif data == "tools":
        edit(cid, mid, tools_text(), tools_menu())
    elif data == "tl:look":
        set_state(uid, step="tool_look")
        edit(cid, mid, "شماره را برای شناسایی بفرستید:", kb(back("tools", "➜ بـازگـشـت به ابزارها")))
    elif data == "tl:fmt":
        set_state(uid, step="tool_fmt")
        edit(cid, mid, "شماره را برای تبدیل فرمت بفرستید:", kb(back("tools", "➜ بـازگـشـت به ابزارها")))
    elif data == "tl:chk":
        set_state(uid, step="tool_chk")
        edit(cid, mid, "شماره را برای بررسی غیرفعال بودن بفرستید:", kb(back("tools", "➜ بـازگـشـت به ابزارها")))
    elif data == "tl:rand":
        rows = [[btn(op, f"rnd:{op}", "primary")] for op in OPERATORS]
        rows.append(back("tools", "➜ بـازگـشـت به ابزارها"))
        edit(cid, mid, "اپراتور را انتخاب کنید:", kb(*rows))
    elif data.startswith("rnd:"):
        op = data.split(":", 1)[1]
        nums = "\n".join(f"{DOT} <code>{random_number(op)}</code>" for _ in range(8))
        edit(cid, mid, f"<b>{esc(op)}</b>\n{SEP}\n{nums}",
             kb([btn("۸ شماره دیگر", f"rnd:{op}", "primary")],
                back("tools", "➜ بـازگـشـت به ابزارها")))
    elif data == "support":
        if store.get_set("support_on", "1") != "1":
            edit(cid, mid, "پشتیبانی موقتا بسته است.", kb(back()))
            return
        set_state(uid, step="support")
        edit(cid, mid, support_text(), kb(back()))
    elif data == "bl":
        if not is_owner(uid) and store.get_set("allow_bl", "0") != "1":
            edit(cid, mid, "شماره‌ای را که می‌خواهید بمبر روی آن غیرفعال باشد ارسال کنید\n\n"
                 "درحال‌حاضر دسترسی به این قابلیت برای شما ممکن نیست !", kb(back()))
            return
        set_state(uid, step="bl")
        edit(cid, mid, "شماره‌ای را که می‌خواهید بمبر روی آن غیرفعال باشد ارسال کنید", kb(back()))
    elif data.startswith("t:r:"):
        _, _, tid, tgt = data.split(":")
        set_state(uid, step="reply", ticket=int(tid), to=int(tgt))
        edit(cid, mid, "پاسخ خود را بفرستید:", kb(back("admin")))
    elif data.startswith("a:"):
        if is_owner(uid):
            admin_route(cid, mid, uid, data)
        else:
            a.say("دسترسی ندارید.", True)


def finish_value(cid, mid, uid):
    st = peek(uid) or {}
    if st.get("sched"):
        merge(uid, step="date")
        edit(cid, mid, "<b>تاریخ اجرا را انتخاب کنید</b>", date_menu())
        return
    merge(uid, step="confirm")
    body, k = confirm(st["target"], st["level"], st["mode"], st["kind"], st["value"])
    edit(cid, mid, body, k)


def create_job(cid, mid, uid, st, minute):
    j, h = st.get("jdate"), st.get("hour")
    if not j or h is None or "kind" not in st or "value" not in st:
        edit(cid, mid, "اطلاعات ناقص است. از ابتدا شروع کنید.", kb(back("attack")))
        return
    try:
        stamp = jalali_to_timestamp(j, int(h), minute)
    except Exception:
        log.exception("j2t %s %s", j, h)
        edit(cid, mid, "تاریخ نامعتبر.", kb(back("attack")))
        return
    if stamp <= int(time.time()) + 30:
        edit(cid, mid, "این زمان گذشته است.", kb(back("attack")))
        return
    kind, val = st["kind"], st["value"]
    store.add_job(uid, st["target"], st["mode"], st["level"], kind,
                  val if kind == "t" else None,
                  val if kind == "c" else None,
                  val if kind == "r" else None, stamp)
    pop(uid)
    edit(cid, mid, f"{CHECK} <b>زمان‌بندی ثبت شد</b>\n\n{DOT} هدف: <code>{st['target']}</code>\n"
         f"{DOT} اجرا: {time.strftime('%Y-%m-%d %H:%M', time.localtime(stamp))}\n"
         f"{DOT} روش: {METHODS[kind]}\n{DOT} سطح: {LEVELS[st['level']]['label']}", kb(back()))


def admin_route(cid, mid, uid, data):
    panel = back("admin", "➜ بـازگـشـت به پنل")
    cancel = back("admin", "➜ انصراف")

    if data == "a:acc":
        edit(cid, mid, access_text(), access_menu())
    elif data.startswith("a:lk_"):
        _, _, kind, k = data.split(":")
        fn = {"lv": locked_lv, "md": locked_md, "mt": locked_mt}[kind]
        store.set_set(f"lk_{kind}_{k}", "0" if fn(k) else "1")
        edit(cid, mid, access_text(), access_menu())
    elif data == "a:bcc":
        set_state(uid, step="bc", mode="copy")
        edit(cid, mid, "پیام همگانی (کپی)\n\nهر نوع پیامی بفرستید: متن، عکس، ویدیو، فایل، "
             "ویس، لوکیشن، استیکر، نظرسنجی. قالب‌بندی و اسپویلر حفظ می‌شود.", kb(cancel))
    elif data == "a:bcf":
        set_state(uid, step="bc", mode="forward")
        edit(cid, mid, "پیام همگانی (فوروارد)\n\nپیام را بفرستید یا فوروارد کنید.", kb(cancel))
    elif data == "a:bcdel":
        items = store.last_sent("bc")
        ok = 0
        for it in items:
            if _call("deleteMessage", chat_id=it["user_id"], message_id=it["msg_id"]).get("ok"):
                ok += 1
        store.clear_sent("bc")
        edit(cid, mid, f"{CHECK} {ok} از {len(items)} پیام پاک شد.", kb(panel))
    elif data == "a:dm":
        set_state(uid, step="dm_id")
        edit(cid, mid, "شناسه عددی کاربر:", kb(cancel))
    elif data == "a:grant":
        set_state(uid, step="grant_id")
        edit(cid, mid, "شناسه عددی برای دادن اشتراک:", kb(cancel))
    elif data == "a:revoke":
        set_state(uid, step="revoke")
        edit(cid, mid, "شناسه عددی برای گرفتن اشتراک:", kb(cancel))
    elif data == "a:block":
        set_state(uid, step="block")
        edit(cid, mid, "شناسه عددی برای مسدودسازی:", kb(cancel))
    elif data == "a:unblock":
        set_state(uid, step="unblock")
        edit(cid, mid, "شناسه عددی برای رفع مسدودی:", kb(cancel))
    elif data == "a:find":
        set_state(uid, step="find")
        edit(cid, mid, "شناسه عددی یا نام کاربری:", kb(cancel))
    elif data == "a:stats":
        t = store.totals()
        edit(cid, mid, f"<b>آمار</b>\n{SEP}\nکاربران: {t['users']:,}\nویژه: {t['premium']:,}\n"
             f"حملات: {t['attacks']:,}\nموفق: {t['sent']:,}\nناموفق: {t['failed']:,}\n"
             f"تماس: {t['calls']:,}\nفهرست غیرفعال: {t['blacklist']:,}", kb(panel))
    elif data == "a:monitor":
        t = store.totals()
        edit(cid, mid, f"<b>پایش</b> {time.strftime('%H:%M:%S')}\n{SEP}\n"
             f"کاربران: {t['users']:,}\nحملات: {t['attacks']:,}\nموفق: {t['sent']:,}\n"
             f"تیکت باز: {t['tickets']:,}\nرم: {rss_mb()}MB\nپروکسی زنده: {PROXIES.alive()}",
             kb([btn("تازه‌سازی", "a:monitor", "primary")], panel))
    elif data == "a:health":
        edit(cid, mid, health_panel(store.top(8, True), store.top(8, False)),
             kb([btn("تازه‌سازی", "a:health", "primary"),
                 btn("پاکسازی مرده‌ها", "a:purge", "danger")], panel))
    elif data == "a:purge":
        n = store.purge_dead()
        edit(cid, mid, f"{CHECK} {n} سرویس مرده حذف شد.", kb(panel))
    elif data == "a:test":
        set_state(uid, step="test_num")
        edit(cid, mid, "<b>تست سلامت آی‌پی</b>\n\nشماره‌ای برای تست بفرستید.\n\n"
             f"{DOT} به همه {len(ALL_APIS):,} سرویس یک درخواست واقعی زده می‌شود\n"
             f"{DOT} سرویس مرده امتیاز منفی می‌گیرد و از صف خارج می‌شود", kb(cancel))
    elif data.startswith("a:users:"):
        users_page(cid, mid, int(data.rsplit(":", 1)[1]))
    elif data == "a:bl":
        edit(cid, mid, bl_panel(store.bl_list()),
             kb([btn("افزودن", "a:bl_add", "danger"), btn("حذف", "a:bl_del", "success")], panel))
    elif data == "a:bl_add":
        set_state(uid, step="bl_add")
        edit(cid, mid, "شماره برای افزودن:", kb(cancel))
    elif data == "a:bl_del":
        set_state(uid, step="bl_del")
        edit(cid, mid, "شماره برای حذف:", kb(cancel))
    elif data == "a:tog_bl":
        store.set_set("allow_bl", "0" if store.get_set("allow_bl", "0") == "1" else "1")
        edit(cid, mid, "<b>پنل مالک</b>", admin_menu())
    elif data == "a:tog_sup":
        store.set_set("support_on", "0" if store.get_set("support_on", "1") == "1" else "1")
        edit(cid, mid, "<b>پنل مالک</b>", admin_menu())
    elif data == "a:set":
        edit(cid, mid, settings_text(), kb(panel))
    elif data == "a:backup":
        try:
            with open(store.path, "rb") as f:
                bot.send_document(cid, f, caption="نسخه پشتیبان")
        except Exception as e:
            send(cid, f"خطا: <code>{esc(e)}</code>")


def users_page(cid, mid, page):
    us = store.users()
    per = 10
    ch = us[page * per:(page + 1) * per]
    lines = [f"<b>کاربران</b> │ صفحه {page + 1}", SEP]
    for u in ch:
        mk = "مسدود" if u["is_blocked"] else ("ویژه" if u.get("plan") == "premium" else "رایگان")
        lines.append(f"{DOT} <code>{u['id']}</code> │ {esc(u['first_name'] or '—')} │ {mk}")
    if not ch:
        lines.append("خالی")
    nav = []
    if page > 0:
        nav.append(btn("قبلی", f"a:users:{page - 1}", "primary"))
    if (page + 1) * per < len(us):
        nav.append(btn("بعدی", f"a:users:{page + 1}", "primary"))
    rows = [nav] if nav else []
    rows.append(back("admin", "➜ بـازگـشـت به پنل"))
    edit(cid, mid, "\n".join(lines), kb(*rows))


# ── حمله ──
def launch(cid, mid, uid, target, lv, md, kind, val, announce=True, job_id=None):
    if not target or not lv or not md:
        edit(cid, mid, "اطلاعات ناقص است. از ابتدا شروع کنید.", kb(back("attack")))
        return None
    if running(uid) >= max_run(uid):
        edit(cid, mid, "به سقف عملیات همزمان رسیده‌اید.", kb(back()))
        return None
    rem = COOLDOWN - (time.time() - LAST.get(uid, 0))
    if rem > 0 and not is_owner(uid) and announce:
        edit(cid, mid, f"{rem:.0f} ثانیه دیگر تلاش کنید.", kb(back()))
        return None
    if not premium(uid):
        if lv != "weak" or md != "SMS":
            edit(cid, mid, "این ترکیب مخصوص نسخه ویژه است.", kb(back()))
            return None
        if (store.quota(uid) or 0) <= 0:
            edit(cid, mid, "سهمیه امروز تمام شد.", kb(back()))
            return None

    target = normalize_phone(target)
    if md != "CALL" and store.blocked(target):
        edit(cid, mid, blocked(target), kb(back()))
        return None
    if not premium(uid) and not store.consume(uid):
        edit(cid, mid, "سهمیه امروز تمام شد.", kb(back()))
        return None

    tok = secrets.token_hex(4)
    e = Engine(target, md, lv, uid, method=kind, value=val if kind != "i" else None)
    with LOCK:
        ACTIVE[tok] = e
        LAST[uid] = time.time()
    pop(uid)

    stop_kb = kb([btn("✕ تـوقـف", f"stop:{tok}", "danger")])
    edit(cid, mid, f"<b>{LOAD[0]}</b>", stop_kb)

    def reporter():
        holder = {"mid": mid}
        i, fails, swaps = 0, 0, 0
        start = time.monotonic()
        last = 0.0
        try:
            while not e.finished.is_set() and not e.stopped:
                el = time.monotonic() - start
                if el < 1.5:
                    edit(cid, holder["mid"], f"<b>{LOAD[i % 3]}</b>", stop_kb)
                    i += 1
                    time.sleep(0.45)
                    continue
                if e.phase == "probe":
                    interval = 1.5
                elif e.method == "r":
                    interval = 2.0
                elif e.amount:
                    interval = 1.0 if (e.amount or 0) <= 30 else 2.5
                elif e.duration:
                    d = e.duration
                    interval = 1.0 if d <= 60 else 3.0 if d <= 300 else 10.0
                else:
                    interval = 3.0
                now = time.monotonic()
                if now - last < interval:
                    time.sleep(0.35)
                    continue
                last = now
                body = live_frame(e, e.snap(el), i)
                r = edit(cid, holder["mid"], body, stop_kb)
                i += 1
                if r.get("ok"):
                    fails = 0
                    swaps += 1
                    if interval >= 10 and swaps >= 12:
                        swaps = 0
                        m2 = send(cid, body, stop_kb)
                        if m2.get("ok"):
                            _call("deleteMessage", chat_id=cid, message_id=holder["mid"])
                            holder["mid"] = m2["result"]["message_id"]
                else:
                    fails += 1
                    if fails >= 3:
                        m2 = send(cid, body, stop_kb)
                        if m2.get("ok"):
                            holder["mid"] = m2["result"]["message_id"]
                            fails = 0
                time.sleep(0.35)
        except Exception:
            log.exception("reporter %s", tok)
        return holder["mid"]

    box = {}

    def run():
        r = None
        try:
            r = e.run(pre_sort=store.get_set("health_pre", "0") == "1")
        except Exception:
            log.exception("engine %s", tok)
        finally:
            e.finished.set()
        try:
            if r:
                store.log_attack(uid, target, md, lv, kind, int(r.get("elapsed") or 0),
                                 r.get("sent", 0), r.get("failed", 0),
                                 r.get("limited", 0), r.get("calls", 0))
        except Exception:
            log.exception("log %s", tok)
        if job_id:
            try:
                store.job_status(job_id, "done" if r and r.get("attempts") else "failed")
            except Exception:
                log.exception("job %s", job_id)
        with LOCK:
            ACTIVE.pop(tok, None)
        time.sleep(1.3)
        tgt = box.get("mid") or mid
        try:
            if not r:
                edit(cid, tgt, "<b>عملیات ناموفق بود</b>", kb(back()))
                return
            if r.get("blocked"):
                edit(cid, tgt, blocked(target), kb(back()))
                return
            reason = (f"عملیات متوقف شد — {e.abort_reason}" if e.abort_reason
                      else "عملیات متوقف شد" if e.stopped else "عملیات به پایان رسید")
            d = e.diag()
            tail = (f"\n{SEP}\n{DOT} کد پاسخ: {esc(d['codes'] or '—')}\n"
                    f"{DOT} خطا: {esc(d['excs'] or '—')}\n{DOT} رم: {d['rss']}MB")
            edit(cid, tgt, report(r, reason) + tail, kb(back()))
        except Exception:
            log.exception("report %s", tok)

    def wrap():
        box["mid"] = reporter()

    threading.Thread(target=wrap, daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    return tok


def job_handler(job):
    uid = job["user_id"]
    kind = job.get("method") or ("c" if job["amount"] else "t")
    val = job.get("rounds") or job.get("amount") or job.get("duration") or 0
    msg = send(uid, f"<b>زمان‌بندی فعال شد</b>\n\n{DOT} هدف: <code>{esc(job['target'])}</code>")
    if not msg.get("ok"):
        store.job_status(job["id"], "failed")
        return
    tok = launch(uid, msg["result"]["message_id"], uid, job["target"], job["level"],
                 job["mode"], kind, val, announce=False, job_id=job["id"])
    if not tok:
        store.job_status(job["id"], "failed")


# ── تست سلامت ──
def run_health_test(cid, mid, uid, number):
    h = Health(number)
    edit(cid, mid, "<b>تست آغاز شد</b>\n\nدر حال بررسی سرویس‌ها...", kb())

    def tick(x):
        try:
            edit(cid, mid, f"<b>تست در جریان</b>\n\n{DOT} پیشرفت: {x.done:,} / {x.total:,}\n"
                 f"{CHECK} سالم: {x.ok:,}\n{LIM} محدود: {x.limited:,}\n{CROSS} مرده: {x.dead:,}", kb())
        except Exception:
            pass

    def runner():
        try:
            h.run(on_tick=tick)
            dead = [n for n, r in h.rows if r == "failed"]
            lines = [f"<b>نتیجه تست</b>\n{SEP}", f"{DOT} بررسی‌شده: {h.done:,}",
                     f"{CHECK} سالم: {h.ok:,}", f"{LIM} محدود: {h.limited:,}",
                     f"{CROSS} مرده: {h.dead:,}", SEP, "<b>نمونه مرده‌ها</b>"]
            lines += [f"{DOT} {esc(n)}" for n in dead[:12]] or ["ندارد"]
            edit(cid, mid, "\n".join(lines),
                 kb([btn("پاکسازی مرده‌ها", "a:purge", "danger")], back("admin")))
        except Exception:
            log.exception("health")
            edit(cid, mid, "تست ناتمام ماند.", kb(back("admin")))

    threading.Thread(target=runner, daemon=True).start()


# ── متن و رسانه ──
@bot.message_handler(func=lambda _: True,
                     content_types=["text", "photo", "video", "document", "voice", "audio",
                                    "animation", "video_note", "sticker", "location", "venue",
                                    "contact", "poll", "dice"])
def on_any(m: types.Message):
    uid = m.from_user.id
    cid = m.chat.id
    store.touch(uid, m.from_user.username or "", m.from_user.first_name or "")
    if not gate(cid, uid):
        return

    st = peek(uid) or {}
    step = st.get("step")
    text = (m.text or "").strip()

    if step == "support":
        support_msg(m, uid)
        return
    if step == "reply" and is_owner(uid):
        reply_msg(m, uid, st)
        return
    if not st:
        send(cid, "برای شروع از /start استفاده کنید.", main_menu(is_owner(uid)))
        return

    if step == "target":
        if not is_valid_phone(text):
            send(cid, "شماره معتبر نیست. نمونه: <code>09123456789</code>")
            return
        t = normalize_phone(text)
        merge(uid, target=t, step="method")
        send(cid, *ask_method(t, premium(uid)))
        return

    if step in ("count", "duration", "rounds"):
        if not text.isdigit():
            send(cid, "عدد بفرستید یا از دکمه‌ها استفاده کنید.")
            return
        n = int(text)
        if step == "duration":
            if not MIN_DURATION <= n <= MAX_DURATION:
                send(cid, f"مقدار باید بین {MIN_DURATION} و {MAX_DURATION} باشد.")
                return
            merge(uid, kind="t", value=n)
        elif step == "rounds":
            if not 1 <= n <= MAX_ROUNDS:
                send(cid, f"عدد بین ۱ و {MAX_ROUNDS} بفرستید.")
                return
            merge(uid, kind="r", value=n)
        else:
            if not 1 <= n <= MAX_COUNT:
                send(cid, f"عدد بین ۱ و {MAX_COUNT} بفرستید.")
                return
            merge(uid, kind="c", value=n)
        st2 = peek(uid) or {}
        if st2.get("sched"):
            merge(uid, step="date")
            send(cid, "<b>تاریخ اجرا را انتخاب کنید</b>", date_menu())
        else:
            merge(uid, step="confirm")
            body, k = confirm(st2["target"], st2["level"], st2["mode"], st2["kind"], n)
            send(cid, body, k)
        return

    if step in ("tool_look", "tool_fmt", "tool_chk"):
        if not is_valid_phone(text):
            send(cid, "شماره معتبر نیست. نمونه: <code>09123456789</code>")
            return
        r = lookup_number(text)
        if step == "tool_chk":
            hit = store.blocked(r["number"])
            send(cid, f"<code>{r['number']}</code>\n" +
                 ("<b>در فهرست غیرفعال است</b>" if hit else "در فهرست غیرفعال نیست"), kb(back("tools")))
            return
        if step == "tool_fmt":
            body = "\n".join(f"{DOT} <code>{v}</code>" for v in r["variants"])
            send(cid, f"<b>فرمت‌های شماره</b>\n{SEP}\n{body}", kb(back("tools")))
            return
        body = (f"<b>شناسایی شماره</b>\n{SEP}\n{DOT} شماره: <code>{r['number']}</code>\n"
                f"{DOT} اپراتور: <b>{esc(r['operator'])}</b>\n"
                f"{DOT} استان تقریبی: <b>{esc(r['province'])}</b>\n"
                f"{DOT} وضعیت: {'غیرفعال' if store.blocked(r['number']) else 'آزاد'}")
        send(cid, body, kb(back("tools")))
        return

    if step == "bl":
        if not is_valid_phone(text):
            send(cid, "شماره معتبر نیست.")
            return
        p = store.bl_add(text, uid, "user")
        pop(uid)
        send(cid, f"<code>{p}</code> غیرفعال شد.", kb(back()))
        return

    if is_owner(uid):
        admin_text(m, uid, step, text, st)


def support_msg(m: types.Message, uid: int):
    tid = store.new_ticket(uid)
    k = kb([btn("پاسخ", f"t:r:{tid}:{uid}", "primary")])
    head = f"<b>تیکت #{tid}</b>\n{DOT} کاربر: {esc(m.from_user.first_name or '—')}\n{DOT} شناسه: <code>{uid}</code>"
    for o in OWNER_IDS:
        send(o, head, k)
        copy_to(o, m.chat.id, m.message_id)
    pop(uid)
    send(m.chat.id, f"{CHECK} پیام ثبت شد. شماره تیکت: <code>{tid}</code>", kb(back()))


def reply_msg(m: types.Message, uid: int, st: dict):
    tgt, tid = st.get("to"), st.get("ticket")
    send(tgt, f"<b>پاسخ پشتیبانی</b>\n{DOT} تیکت <code>{tid}</code>")
    r = copy_to(tgt, m.chat.id, m.message_id)
    if tid and r.get("ok"):
        store.close_ticket(int(tid))
    pop(uid)
    send(m.chat.id, f"{CHECK} پاسخ ارسال شد." if r.get("ok") else "ارسال پاسخ ناموفق بود.",
         kb(back("admin")))


def admin_text(m: types.Message, uid: int, step: str, text: str, st: dict):
    cid = m.chat.id
    if step == "bc":
        mode = st.get("mode", "copy")
        pop(uid)
        users = store.users()
        send(cid, f"ارسال به {len(users)} کاربر آغاز شد.")
        ok = 0
        for u in users:
            try:
                if mode == "forward":
                    r = fwd_to(u["id"], cid, m.message_id)
                else:
                    r = copy_to(u["id"], cid, m.message_id)
                if r.get("ok"):
                    ok += 1
                    store.add_sent(u["id"], r["result"]["message_id"], "bc")
            except Exception:
                pass
            time.sleep(0.045)
        send(cid, f"ارسال شد: {ok} از {len(users)}")
        return
    if step == "test_num":
        if not is_valid_phone(text):
            send(cid, "شماره معتبر نیست.")
            return
        pop(uid)
        run_health_test(cid, m.message_id, uid, text)
        return
    if step == "dm_id":
        if not text.isdigit():
            send(cid, "شناسه معتبر نیست.")
            return
        merge(uid, to=int(text), step="dm_text")
        send(cid, "متن پیام:")
        return
    if step == "dm_text":
        pop(uid)
        r = send(int(st["to"]), f"<b>پیام مدیریت</b>\n\n{esc(text)}")
        if r.get("ok"):
            store.add_sent(int(st["to"]), r["result"]["message_id"], "dm")
        send(cid, "ارسال شد." if r.get("ok") else "ناموفق.")
        return
    if step == "grant_id":
        if not text.isdigit():
            send(cid, "شناسه معتبر نیست.")
            return
        merge(uid, to=int(text), step="grant_days")
        send(cid, "مدت به روز. برای همیشگی ۰ بفرستید.")
        return
    if step == "grant_days":
        if not text.isdigit():
            send(cid, "عدد روز را بفرستید.")
            return
        t, d = int(st["to"]), int(text)
        store.set_plan(t, d)
        pop(uid)
        send(cid, f"<code>{t}</code> اشتراک گرفت ({'همیشگی' if d == 0 else f'{d} روز'}).")
        return
    if step == "revoke":
        if not text.isdigit():
            send(cid, "شناسه معتبر نیست.")
            return
        t = int(text)
        store.revoke(t)
        pop(uid)
        send(cid, f"اشتراک <code>{t}</code> برداشته شد.")
        return
    if step in ("block", "unblock"):
        if not text.isdigit():
            send(cid, "شناسه معتبر نیست.")
            return
        t = int(text)
        store.block(t, step == "block")
        pop(uid)
        send(cid, f"<code>{t}</code> {'مسدود' if step == 'block' else 'آزاد'} شد.")
        return
    if step == "find":
        pop(uid)
        q = text.lstrip("@").lower()
        found = [u for u in store.users() if str(u["id"]) == q or (u["username"] or "").lower() == q]
        if not found:
            send(cid, "کاربری یافت نشد.")
            return
        for u in found[:5]:
            send(cid, f"<code>{u['id']}</code>\n{esc(u['first_name'] or '—')}\n"
                      f"@{esc(u['username'] or '—')}\nوضعیت: {esc(u.get('plan') or 'free')}\n"
                      f"حملات: {u['total_attacks']}")
        return
    if step in ("bl_add", "bl_del"):
        if not is_valid_phone(text):
            send(cid, "شماره معتبر نیست.")
            return
        pop(uid)
        if step == "bl_add":
            p = store.bl_add(text, uid, "admin")
            send(cid, f"<code>{p}</code> اضافه شد.")
        else:
            p = normalize_phone(text)
            send(cid, f"<code>{p}</code> حذف شد." if store.bl_del(p) else "در فهرست نبود.")
        return


# ── سلامت و اجرا ──
START_TS = time.time()


def health_server():
    port = os.getenv("PORT")
    if not port:
        return

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            b = json.dumps({"bot": BRAND, "version": VERSION, "status": "ok",
                            "uptime": int(time.time() - START_TS),
                            "endpoints": len(ALL_APIS), "active": len(ACTIVE),
                            "rss": rss_mb(), "proxies": PROXIES.alive()}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("0.0.0.0", int(port)), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log.info("health on :%s", port)


def bootstrap():
    try:
        bot.delete_webhook(drop_pending_updates=True)
    except Exception:
        log.exception("del webhook")
    try:
        bot.set_my_commands([
            types.BotCommand("start", "منوی اصلی"),
            types.BotCommand("cancel", "توقف عملیات"),
            types.BotCommand("stats", "آمار من"),
            types.BotCommand("diag", "تست سرویس‌ها"),
            types.BotCommand("id", "شناسه من"),
        ])
    except Exception:
        log.exception("commands")


def main():
    log.info("%s %s │ owners=%s │ endpoints=%s │ proxies=%s",
             BRAND, VERSION, OWNER_IDS, len(ALL_APIS), PROXIES.alive())
    n = store.recover_jobs()
    if n:
        log.info("recovered %s stuck jobs", n)
    threading.Thread(target=purge, daemon=True).start()
    health_server()
    bootstrap()
    start_job_loop(job_handler)
    while True:
        try:
            bot.infinity_polling(timeout=30, long_polling_timeout=25,
                                 allowed_updates=["message", "callback_query"])
        except Exception:
            log.exception("polling")
            time.sleep(5)


if __name__ == "__main__":
    main()
