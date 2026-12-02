#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ᴘ.ʏ ʙᴏᴍʙᴇʀ — BOT"""

from __future__ import annotations

import json, logging, os, random, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import requests
import telebot
from telebot import types

from core import (
    ALL_APIS, BOT_TOKEN, BRAND, CALL_APIS, COOLDOWN, COUNT_PRESETS, DURATION_PRESETS,
    Engine, FORCE_CHANNELS, Health, LEVELS, LEVEL_ORDER, MAX_COUNT, MAX_DURATION,
    MIN_DURATION, MODES, OWNER_IDS, SMS_APIS, VERSION, is_valid_phone, jalali_pretty,
    jalali_str, jalali_to_timestamp, normalize_phone, start_job_loop, store,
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

SEP = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
ARROW, CHECK, CROSS, DOT = "➜", "✓", "✕", "•"
LIM, ACC, ETA, SPD = "≡", "≃", "≈", "∿"
BACK_LABEL = "➜ بـازگـشـت"
UNLOCK, LOCKED = "🔓", "🔒"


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


# ── متن‌ها ──
def welcome(name, uid, mention):
    return (
        f"<b>پی.وای بمبر │ {BRAND}</b>\nورژن : <b>{VERSION}</b>\n\n"
        "— بزرگترین انجین ارسال انبوه [ OTC ] پیامک [ SMS ] و تماس [ CALL ] ایرانی و بین‌المللی\n\n"
        "— قابلیت‌ها\n\n"
        "- پشتیبانی از سرویس های معروف روبیکا، اسنپ، دیوار، تپسی، دیجی‌کالا، واتساپ، تلگرام، اینستاگرام، اوبر، اسنپ‌چت و توییتر و..\n"
        "- بیش از ۷۰۰ آی‌پی زنده\n- پروکسی هوشمند و چرخشی\n- گزارش وضعیت زنده\n"
        "- آمار کلی پیشرفته\n- پشتیبانی از سه حالت قدرتمند\n- حمله زمان‌بندی شده\n- رابط کاربری ساده و آسان\n\n"
        f"{DOT} کاربر: {mention}\n{DOT} شناسه: <code>{uid}</code>\n"
        f"{DOT} وضعیت: {status_line(uid)}\n"
        f"{DOT} سرویس پیامکی: {len(SMS_APIS):,}\n{DOT} سرویس تماسی: {len(CALL_APIS):,}"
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


def force_join(m):
    ch = "\n".join(f"{DOT} @{c}" for c in m)
    return f"<b>عضویت اجباری</b>\n{SEP}\n\nابتدا در کانال‌های زیر عضو شوید:\n\n{ch}\n\nسپس «عضو شدم» را بزنید {ARROW}"


def force_join_kb(m):
    rows = [[btn_url(f"@{c}", f"https://t.me/{c}", "primary")] for c in m]
    rows.append([btn(f"{CHECK} عضو شدم", "check_join", "success")])
    return kb(*rows)


def level_menu(p):
    rows = []
    for k in LEVEL_ORDER:
        c = LEVELS[k]
        sp = (f"۱ در هر {int(1 / c['rate'])} ثانیه" if c["rate"] < 1
              else f"{int(c['rate'] * 2)} در هر ۲ ثانیه") if c["rate"] else "بی‌نهایت"
        rows.append([btn(f"{c['label']} {UNLOCK if p else LOCKED} — {sp}", f"lv:{k}", "primary")])
    rows.append(back())
    return kb(*rows)


def mode_menu(p):
    rows = []
    for k, l in MODES.items():
        rows.append([btn(f"{l} {UNLOCK if (p or k == 'SMS') else LOCKED}", f"md:{k}", "primary")])
    rows.append(back("attack", "➜ بـازگـشـت به سطح"))
    return kb(*rows)


def ask_target(lv, md):
    return (f"– سطح : {LEVELS[lv]['label']}\n– نوع : {MODES[md]}\n\n"
            "لطفا شماره مورد نظر خود «هدف» را ارسال کنید :\n\n"
            f"{DOT} 09123456789\n{DOT} 9123456789\n{DOT} +989123456789")


def ask_method(t, p):
    rows = [
        [btn("حمله با تعداد", "mth:c", "primary")],
        [btn("حمله با زمان", "mth:d", "primary")],
        [btn(f"زمان‌بندی حمله {UNLOCK if p else LOCKED}", "mth:s", "primary")],
        back("attack", "➜ بـازگـشـت به نوع"),
    ]
    return (f"<b>روش حمله</b>\n{SEP}\nهدف: <code>{t}</code>\n\nروش ارسال را انتخاب کنید:\n\n"
            f"{DOT} تعداد — توقف پس از رسیدن به عدد مشخص\n"
            f"{DOT} زمان — توقف پس از پایان مدت\n"
            f"{DOT} زمان‌بندی — اجرای خودکار در تاریخ و ساعت انتخابی"), kb(*rows)


def ask_count(t, sch):
    ch = [btn(str(n), f"cn:{n}", "primary") for n in COUNT_PRESETS]
    rows = [ch[i:i + 3] for i in range(0, len(ch), 3)]
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    h = "<b>زمان‌بندی</b> — تعداد" if sch else "<b>تعداد درخواست</b>"
    return f"{h}\n{SEP}\nهدف: <code>{t}</code>\n\nتعداد را انتخاب یا وارد کنید. سقف: {MAX_COUNT}", kb(*rows)


def ask_duration(t, sch):
    ch = [btn(f"{s} ثانیه" if s < 60 else f"{s // 60} دقیقه", f"dr:{s}", "primary") for s in DURATION_PRESETS]
    rows = [ch[i:i + 3] for i in range(0, len(ch), 3)]
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    h = "<b>زمان‌بندی</b> — مدت" if sch else "<b>مدت زمان</b>"
    return (f"{h}\n{SEP}\nهدف: <code>{t}</code>\n\n"
            f"عددی بین {MIN_DURATION} تا {MAX_DURATION} ثانیه بفرستید یا بازه آماده را انتخاب کنید."), kb(*rows)


def confirm(t, lv, md, kind, val, p):
    a = f"{val} درخواست" if kind == "c" else mmss(val)
    rows = [[btn(f"{CHECK} تایید و شروع", f"go:{kind}:{val}", "success")]]
    if p:
        rows.append([btn("زمان‌بندی حمله", "sch", "primary")])
    rows.append(back("mthb", "➜ بـازگـشـت به روش"))
    return (f"<b>بازبینی نهایی</b>\n{SEP}\n{DOT} هدف: <code>{t}</code>\n"
            f"{DOT} سطح: <b>{LEVELS[lv]['label']}</b>\n{DOT} نوع: <b>{MODES[md]}</b>\n"
            f"{DOT} مقدار: <b>{a}</b>\n{SEP}\nدر صورت تایید، عملیات آغاز می‌شود {ARROW}"), kb(*rows)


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
    names = list(e.last_names)
    n = random.choice(names) if names else "سرویس"
    if s["amount"]:
        clock, prog = f"{s['attempts']} / {s['amount']}", bar(s["attempts"], s["amount"])
        eta = max(0, (s["amount"] - s["attempts"]) / max(s["rps"], 0.3))
    else:
        tot = s["duration"] or 1
        clock, prog, eta = f"{mmss(s['elapsed'])} / {mmss(tot)}", bar(s["elapsed"], tot), max(0, tot - s["elapsed"])
    return (f"درحـال حـمـله{DOTS[i % 3]} [{n}]\n\n"
            f"{DOT} شماره مورد نظر : <code>{s['target']}</code>\n{DOT} زمان : {clock}\n{prog}\n\n"
            f"– گـزارش زنـده\n{CHECK} عملیات موفق : {s['sent']:,}\n"
            f"{CROSS} عملیات ناموفق : {s['failed']:,}\n{LIM} محدود شده : {s['limited']:,}\n"
            f"{ACC} دقت تقریبی : {s['accuracy']:.0f}%\n"
            f"{ETA} زمان باقی مانده تقریبی : {hhmmss(eta)}\n{SPD} سرعت : {s['rps']:.1f} برثانیه")


def report(d, reason):
    a = f"{d['attempts']} از {d['amount']} درخواست" if d.get("amount") else mmss(d.get("duration") or 0)
    return (f"<b>{reason}</b>\n{SEP}\n{DOT} هدف: <code>{d['target']}</code>\n"
            f"{DOT} سطح: <b>{LEVELS[d['level']]['label']}</b>\n{DOT} نوع: <b>{MODES[d['mode']]}</b>\n"
            f"{DOT} مقدار: <b>{a}</b>\n{SEP}\n{CHECK} موفق: {d['sent']:,}\n"
            f"{CROSS} ناموفق: {d['failed']:,}\n{LIM} محدودشده: {d['limited']:,}\n"
            f"{ACC} دقت: {d['accuracy']:.0f}%\n{SPD} میانگین: {d['rps']:.1f} برثانیه")


def blocked(t):
    return (f"<b>شماره غیرفعال است</b>\n{SEP}\n<code>{normalize_phone(t)}</code> "
            "در فهرست غیرفعال‌ها ثبت شده است.\n\nحالت تماس روی این شماره کار می‌کند.")


def my_stats(u, hist, jobs):
    lines = ["<b>آمـار مـن</b>", SEP, f"{DOT} کاربر: {u.get('first_name') or '—'}",
             f"{DOT} تعداد حملات: {u.get('total_attacks', 0):,}",
             f"{DOT} مجموع ارسال: {u.get('total_sent', 0):,}", SEP, "<b>آخـریـن عـمـلـیـات</b>"]
    lines += [f"{DOT} <code>{i['target']}</code> │ {i.get('level','—')} │ {CHECK} {i.get('sent',0):,} │ {CROSS} {i.get('failed',0):,}"
              for i in hist] or ["هنوز عملیاتی ثبت نشده است."]
    if jobs:
        lines += [SEP, "<b>زمـان‌بنـدی‌هـا</b>"]
        for j in jobs:
            lines.append(f"{DOT} <code>{j['target']}</code> │ "
                         f"{time.strftime('%m-%d %H:%M', time.localtime(j['run_at']))} │ {j['status']}")
    return "\n".join(lines)


def live_stats(t):
    return (f"<b>آمـار زنـده</b>\n{SEP}\n{DOT} کاربران: {t['users']:,}\n"
            f"{DOT} کاربران ویژه: {t['premium']:,}\n{DOT} حملات: {t['attacks']:,}\n"
            f"{DOT} پیامک موفق: {t['sent']:,}\n{DOT} ناموفق: {t['failed']:,}\n"
            f"{DOT} تماس: {t['calls']:,}\n{DOT} فهرست غیرفعال: {t['blacklist']:,}\n"
            f"{DOT} تیکت باز: {t['tickets']:,}\n{DOT} سرویس‌ها: {len(ALL_APIS):,}\n{SEP}\n"
            f"به‌روزرسانی: {time.strftime('%H:%M:%S')}")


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
    return (f"<b>راهنما</b>\n{SEP}\n<b>سطوح</b>\n{DOT} ضعیف — یک درخواست در هر ۵ ثانیه\n"
            f"{DOT} معمولی — ده درخواست در هر ۲ ثانیه\n{DOT} ویژه — بدون محدودیت نرخ\n\n"
            f"<b>نوع</b>\n{DOT} {MODES['SMS']}\n{DOT} {MODES['CALL']}\n{DOT} {MODES['NUCLEAR']}\n\n"
            f"<b>روش</b>\n{DOT} تعداد — توقف پس از رسیدن به عدد\n{DOT} زمان — توقف پس از پایان مدت\n"
            f"{DOT} زمان‌بندی — اجرای خودکار در تاریخ و ساعت تهران (ویژه)\n\n"
            f"<b>سه حالت نتیجه</b>\n{DOT} موفق — پذیرفته‌شده\n{DOT} محدودشده — نرخ بسته شده\n"
            f"{DOT} ناموفق — رد یا خطای شبکه\n\n<b>دقت</b>\nهر پاسخ با کد وضعیت و بدنه ارزیابی می‌شود "
            "و درصد دقت روی پاسخ‌های قابل‌تفکیک محاسبه می‌شود.\n\n"
            f"<b>دستورها</b>\n{DOT} /start\n{DOT} /cancel\n{DOT} /stats\n{DOT} /id")


def support_text():
    return ("لطفا پیام خود را برای پشتیبانی درقالب متن / رسانه ارسال کنید :\n\n"
            f"{DOT} متن، عکس، ویدیو و فایل پذیرفته می‌شود\n{DOT} پاسخ در همین ربات می‌آید")


def admin_menu():
    bl = "روشن" if store.get_set("allow_bl", "0") == "1" else "خاموش"
    sp = "روشن" if store.get_set("support_on", "1") == "1" else "خاموش"
    return kb(
        [btn("پیام همگانی (کپی)", "a:bcc", "primary"), btn("پیام همگانی (فوروارد)", "a:bcf", "primary")],
        [btn("پیام به کاربر", "a:dm", "primary")],
        [btn("دادن اشتراک", "a:grant", "success"), btn("گرفتن اشتراک", "a:revoke", "danger")],
        [btn("مسدودسازی", "a:block", "danger"), btn("رفع مسدودی", "a:unblock", "success")],
        [btn("آمار تفصیلی", "a:stats", "primary"), btn("پایش زنده", "a:monitor", "danger")],
        [btn("فهرست کاربران", "a:users:0", "primary"), btn("جستجوی کاربر", "a:find", "primary")],
        [btn("فهرست غیرفعال", "a:bl", "danger"), btn("سلامت سرویس‌ها", "a:health", "primary")],
        [btn("تست سلامت آی‌پی", "a:test", "success")],
        [btn(f"غیرفعال‌سازی کاربران: {bl}", "a:tog_bl", "primary")],
        [btn(f"پشتیبانی: {sp}", "a:tog_sup", "primary")],
        [btn("تنظیمات", "a:set", "primary"), btn("نسخه پشتیبان", "a:backup", "success")],
        back(),
    )


def bl_panel(items):
    lines = ["<b>فهرست غیرفعال</b>", SEP]
    lines += [f"{DOT} <code>{i['phone']}</code> │ <code>{i['added_by']}</code>" for i in items] or ["خالی است."]
    return "\n".join(lines)


def health_panel(best, worst):
    lines = ["<b>سلامت سرویس‌ها</b>", SEP, "<b>سالم‌ترین</b>"]
    lines += [f"{DOT} {r['score']:+d} │ {r['key']}" for r in best] or ["داده‌ای نیست."]
    lines += [SEP, "<b>ضعیف‌ترین</b>"]
    lines += [f"{DOT} {r['score']:+d} │ {r['key']}" for r in worst] or ["داده‌ای نیست."]
    return "\n".join(lines)


def settings_text():
    v = {"سرویس کل": f"{len(ALL_APIS):,}", "سرویس پیامکی": f"{len(SMS_APIS):,}",
         "سرویس تماسی": f"{len(CALL_APIS):,}", "نخ پیش‌فرض": "بر اساس سطح",
         "سقف مدت": f"{MAX_DURATION} ثانیه", "سقف تعداد": MAX_COUNT,
         "فاصله حملات": f"{COOLDOWN} ثانیه", "سهمیه رایگان": "۱ روزانه",
         "مالکان": "، ".join(map(str, OWNER_IDS)), "کانال‌ها": "، ".join(FORCE_CHANNELS) or "—"}
    return "<b>تنظیمات</b>\n" + SEP + "\n" + "\n".join(f"{DOT} {k}: {v_}" for k, v_ in v.items())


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
    return sum(1 for e in ACTIVE.values() if e.uid == uid and not e.stopped)


def max_run(uid):
    return 3 if is_owner(uid) else (2 if store.plan(uid) == "premium" else 1)


def home(cid, mid, uid):
    pop(uid)
    u = store.user(uid) or {}
    n = u.get("first_name") or "کاربر"
    edit(cid, mid, welcome(n, uid, f'<a href="tg://user?id={uid}">{n}</a>'), main_menu(is_owner(uid)))


# ── دستورها ──
@bot.message_handler(commands=["start"])
def cmd_start(m: types.Message):
    uid = m.from_user.id
    store.touch(uid, m.from_user.username or "", m.from_user.first_name or "")
    if not gate(m.chat.id, uid):
        return
    n = m.from_user.first_name or "کاربر"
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
        send(m.chat.id, live_stats(store.totals()))


@bot.message_handler(commands=["cancel"])
def cmd_cancel(m: types.Message):
    uid = m.from_user.id
    act = [e for e in ACTIVE.values() if e.uid == uid and not e.stopped]
    if not act:
        send(m.chat.id, "عملیات فعالی ندارید.")
        return
    for e in act:
        e.stop("درخواست کاربر")
    send(m.chat.id, f"{len(act)} عملیات در حال توقف است.")


# ── روتر ──
@bot.callback_query_handler(func=lambda _: True)
def on_cb(cb: types.CallbackQuery):
    uid = cb.from_user.id
    cid, mid, data = cb.message.chat.id, cb.message.message_id, cb.data or ""
    store.touch(uid, cb.from_user.username or "", cb.from_user.first_name or "")

    m = missing(uid)
    if m:
        answer(cb.id, "ابتدا در کانال‌ها عضو شوید.", alert=True)
        edit(cid, mid, force_join(m), force_join_kb(m))
        return
    u = store.user(uid)
    if u and u["is_blocked"] and not is_owner(uid):
        answer(cb.id, "دسترسی شما مسدود است.", alert=True)
        return

    answer(cb.id)
    try:
        route(cid, mid, uid, data, cb.id)
    except Exception:
        log.exception("cb %s", data)
        edit(cid, mid, "خطایی رخ داد. دوباره تلاش کنید.", kb(back()))


def route(cid, mid, uid, data, cbid=None):
    st = peek(uid) or {}

    if data == "home":
        home(cid, mid, uid)
    elif data == "admin":
        if not is_owner(uid):
            edit(cid, mid, "دسترسی ندارید.", kb(back()))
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
        edit(cid, mid, "لطفا سطح بمبر را انتخاب کنید :", level_menu(premium(uid)))
    elif data.startswith("lv:"):
        lv = data.split(":", 1)[1]
        if not premium(uid) and lv != "weak":
            answer(cbid, "این سطح مخصوص نسخه ویژه است.", alert=True)
        merge(uid, step="mode", level=lv)
        edit(cid, mid, "لطفا نوع بمبر را انتخاب کنید :", mode_menu(premium(uid)))
    elif data.startswith("md:"):
        md = data.split(":", 1)[1]
        lv = st.get("level", "weak")
        if not premium(uid) and md != "SMS":
            answer(cbid, "این نوع مخصوص نسخه ویژه است.", alert=True)
        merge(uid, step="target", level=lv, mode=md)
        edit(cid, mid, ask_target(lv, md), kb(back("attack", "➜ بـازگـشـت به نوع")))
    elif data == "mth:c":
        merge(uid, step="count", sched=False)
        edit(cid, mid, *ask_count(st["target"], False))
    elif data == "mth:d":
        merge(uid, step="duration", sched=False)
        edit(cid, mid, *ask_duration(st["target"], False))
    elif data == "mth:s":
        if not premium(uid):
            edit(cid, mid, "زمان‌بندی مخصوص نسخه ویژه است.", kb(back("attack")))
            return
        merge(uid, step="count", sched=True)
        edit(cid, mid, *ask_count(st["target"], True))
    elif data == "mthb":
        merge(uid, step="method")
        edit(cid, mid, *ask_method(st["target"], premium(uid)))
    elif data.startswith("cn:"):
        merge(uid, kind="c", value=int(data.split(":", 1)[1]))
        finish_value(cid, mid, uid)
    elif data.startswith("dr:"):
        merge(uid, kind="d", value=int(data.split(":", 1)[1]))
        finish_value(cid, mid, uid)
    elif data == "sch":
        if not premium(uid):
            edit(cid, mid, "زمان‌بندی مخصوص نسخه ویژه است.", kb(back("attack")))
            return
        merge(uid, sched=True, step="date")
        edit(cid, mid, "<b>تاریخ اجرا را انتخاب کنید</b>", date_menu())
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
        e = ACTIVE.get(int(data.split(":", 1)[1]))
        if e and not e.stopped:
            e.stop("درخواست کاربر")
        else:
            edit(cid, mid, "عملیات فعالی وجود ندارد.", kb(back()))
    elif data == "live":
        edit(cid, mid, live_stats(store.totals()), kb([btn("تازه‌سازی", "live", "primary")], back()))
    elif data == "me":
        edit(cid, mid, my_stats(store.user(uid) or {}, store.user_attacks(uid), store.user_jobs(uid)), kb(back()))
    elif data == "plan":
        edit(cid, mid, plan_text(uid), kb(back()))
    elif data == "help":
        edit(cid, mid, help_text(), kb(back()))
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


def finish_value(cid, mid, uid):
    st = peek(uid) or {}
    if st.get("sched"):
        merge(uid, step="date")
        edit(cid, mid, "<b>تاریخ اجرا را انتخاب کنید</b>", date_menu())
        return
    merge(uid, step="confirm")
    body, k = confirm(st["target"], st["level"], st["mode"], st["kind"], st["value"], premium(uid))
    edit(cid, mid, body, k)


def create_job(cid, mid, uid, st, minute):
    j, h = st.get("jdate"), st.get("hour")
    if not j or h is None or "kind" not in st:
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
    store.add_job(uid, st["target"], st["mode"], st["level"],
                  st["value"] if st["kind"] == "d" else None,
                  st["value"] if st["kind"] == "c" else None, stamp)
    pop(uid)
    edit(cid, mid, f"{CHECK} <b>زمان‌بندی ثبت شد</b>\n\n{DOT} هدف: <code>{st['target']}</code>\n"
         f"{DOT} اجرا: {time.strftime('%Y-%m-%d %H:%M', time.localtime(stamp))}\n"
         f"{DOT} سطح: {LEVELS[st['level']]['label']}", kb(back()))


def admin_route(cid, mid, uid, data):
    panel = back("admin", "➜ بـازگـشـت به پنل")
    cancel = back("admin", "➜ انصراف")

    if data == "a:bcc":
        set_state(uid, step="bc", mode="copy")
        edit(cid, mid, "پیام همگانی (کپی)\n\nهر نوع پیامی بفرستید: متن، عکس، ویدیو، فایل، "
             "ویس، لوکیشن، استیکر، نظرسنجی. قالب‌بندی و اسپویلر حفظ می‌شود.", kb(cancel))
    elif data == "a:bcf":
        set_state(uid, step="bc", mode="forward")
        edit(cid, mid, "پیام همگانی (فوروارد)\n\nپیام را بفرستید یا فوروارد کنید.", kb(cancel))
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
        edit(cid, mid, live_stats(store.totals()), kb(panel))
    elif data == "a:monitor":
        edit(cid, mid, live_stats(store.totals()), kb([btn("تازه‌سازی", "a:monitor", "primary")], panel))
    elif data == "a:health":
        edit(cid, mid, health_panel(store.top(8, True), store.top(8, False)),
             kb([btn("تازه‌سازی", "a:health", "primary"),
                 btn("پاکسازی مرده‌ها", "a:purge", "danger")], panel))
    elif data == "a:purge":
        n = store.purge_dead()
        edit(cid, mid, f"{CHECK} {n} سرویس مرده از صف حذف شد.", kb(panel))
    elif data == "a:test":
        set_state(uid, step="test_num")
        edit(cid, mid, "<b>تست سلامت آی‌پی</b>\n\nشماره‌ای برای تست بفرستید.\n\n"
             f"{DOT} به همه سرویس‌ها یک درخواست واقعی زده می‌شود\n"
             f"{DOT} سرویس‌های مرده امتیاز منفی می‌گیرند و از صف خارج می‌شوند\n"
             f"{DOT} عملیات در پس‌زمینه با {len(ALL_APIS):,} سرویس اجرا می‌شود", kb(cancel))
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
            send(cid, f"خطا: <code>{e}</code>")


def users_page(cid, mid, page):
    us = store.users()
    per = 10
    ch = us[page * per:(page + 1) * per]
    lines = [f"<b>کاربران</b> │ صفحه {page + 1}", SEP]
    for u in ch:
        mk = "مسدود" if u["is_blocked"] else ("ویژه" if u.get("plan") == "premium" else "رایگان")
        lines.append(f"{DOT} <code>{u['id']}</code> │ {u['first_name'] or '—'} │ {mk}")
    if not ch:
        lines.append("خالی")
    nav = []
    if page > 0:
        nav.append(btn("قبلی", f"a:users:{page - 1}", "primary"))
    if (page + 1) * per < len(us):
        nav.append(btn("بعدی", f"a:users:{page + 1}", "primary"))
    rows = [nav] if nav else []
    rows.append(back("admin", "➜ بـازگـشـت به پنل"))
    edit(cid, mid, "\n".join(rows and lines), kb(*rows))


# ── حمله ──
def launch(cid, mid, uid, target, lv, md, kind, val, announce=True):
    if not target or not lv or not md:
        edit(cid, mid, "اطلاعات ناقص است. از ابتدا شروع کنید.", kb(back("attack")))
        return
    if running(uid) >= max_run(uid):
        edit(cid, mid, "به سقف عملیات همزمان رسیده‌اید.", kb(back()))
        return
    rem = COOLDOWN - (time.time() - LAST.get(uid, 0))
    if rem > 0 and not is_owner(uid) and announce:
        edit(cid, mid, f"{rem:.0f} ثانیه دیگر تلاش کنید.", kb(back()))
        return
    if not premium(uid):
        if lv != "weak" or md != "SMS":
            edit(cid, mid, "این ترکیب مخصوص نسخه ویژه است.", kb(back()))
            return
        if (store.quota(uid) or 0) <= 0:
            edit(cid, mid, "سهمیه امروز تمام شد.", kb(back()))
            return

    target = normalize_phone(target)
    if md != "CALL" and store.blocked(target):
        edit(cid, mid, blocked(target), kb(back()))
        return

    e = Engine(target, md, lv, uid, duration=val if kind == "d" else None,
               amount=val if kind == "c" else None)
    ACTIVE[uid] = e
    LAST[uid] = time.time()
    store.consume(uid)
    pop(uid)

    stop_kb = kb([btn("✕ تـوقـف", f"stop:{uid}", "danger")])
    edit(cid, mid, f"<b>{LOAD[0]}</b>", stop_kb)

    def anim():
        try:
            start, i = time.monotonic(), 0
            while not e.finished.is_set() and not e.stopped:
                el = time.monotonic() - start
                if el < 1.6:
                    edit(cid, mid, f"<b>{LOAD[i % 3]}</b>", stop_kb)
                    delay = 0.55
                else:
                    edit(cid, mid, live_frame(e, e.snap(el), i), stop_kb)
                    delay = 12 if e.amount else (60 if (e.duration or 0) > 900
                                                 else 30 if (e.duration or 0) > 300
                                                 else 15 if (e.duration or 0) > 60 else 8)
                i += 1
                time.sleep(delay)
        except Exception:
            log.exception("anim %s", uid)

    threading.Thread(target=anim, daemon=True).start()

    def run():
        r = None
        try:
            r = e.run()
        except Exception:
            log.exception("engine %s", uid)
        finally:
            e.finished.set()
        try:
            if r:
                store.log_attack(uid, target, md, lv, int(r.get("elapsed") or 0),
                                 r.get("sent", 0), r.get("failed", 0),
                                 r.get("limited", 0), r.get("calls", 0))
        except Exception:
            log.exception("log %s", uid)
        ACTIVE.pop(uid, None)
        time.sleep(1.2)
        try:
            if not r:
                edit(cid, mid, "<b>عملیات ناموفق بود</b>", kb(back()))
                return
            if r.get("blocked"):
                edit(cid, mid, blocked(target), kb(back()))
                return
            reason = (f"عملیات متوقف شد — {e.abort_reason}" if e.abort_reason
                      else "عملیات متوقف شد" if e.stopped else "عملیات به پایان رسید")
            edit(cid, mid, report(r, reason), kb(back()))
        except Exception:
            log.exception("report %s", uid)

    threading.Thread(target=run, daemon=True).start()


def job_handler(job):
    uid = job["user_id"]
    kind = "c" if job["amount"] else "d"
    val = job["amount"] or job["duration"]
    msg = send(uid, f"<b>زمان‌بندی فعال شد</b>\n\n{DOT} هدف: <code>{job['target']}</code>")
    if not msg.get("ok"):
        store.job_status(job["id"], "failed")
        return
    try:
        launch(uid, msg["result"]["message_id"], uid, job["target"], job["level"],
               job["mode"], kind, val, announce=False)
        store.job_status(job["id"], "done")
    except Exception:
        log.exception("job %s", job["id"])
        store.job_status(job["id"], "failed")


# ── تست سلامت ──
def run_health_test(cid, mid, uid, number):
    h = Health(number)
    edit(cid, mid, "<b>تست آغاز شد</b>\n\nدر حال بررسی همه سرویس‌ها...", kb())

    def tick(x):
        try:
            edit(cid, mid, f"<b>تست در جریان</b>\n\n{DOT} پیشرفت: {x.done:,} / {x.total:,}\n"
                 f"{CHECK} سالم: {x.ok:,}\n≡ محدود: {x.limited:,}\n{CROSS} مرده: {x.dead:,}", kb())
        except Exception:
            pass

    def runner():
        h.run(on_tick=tick)
        dead = [r for r in h.rows if r[2] == FAILED]
        lines = [f"<b>نتیجه تست</b>\n{SEP}", f"{DOT} بررسی‌شده: {h.done:,}",
                 f"{CHECK} سالم: {h.ok:,}", f"≡ محدود: {h.limited:,}", f"{CROSS} مرده: {h.dead:,}",
                 SEP, "<b>نمونه سرویس‌های مرده</b>"]
        lines += [f"{DOT} {n}" for n, _, _ in dead[:12]] or ["ندارد"]
        edit(cid, mid, "\n".join(lines),
             kb([btn("پاکسازی مرده‌ها", "a:purge", "danger")], back("admin")))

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

    if step in ("count", "duration", "confirm"):
        if not text.isdigit():
            send(cid, "عدد بفرستید یا از دکمه‌ها استفاده کنید.")
            return
        n = int(text)
        if step == "duration":
            if not MIN_DURATION <= n <= MAX_DURATION:
                send(cid, f"مقدار باید بین {MIN_DURATION} و {MAX_DURATION} باشد.")
                return
            merge(uid, kind="d", value=n)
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
            body, k = confirm(st2["target"], st2["level"], st2["mode"], st2["kind"], n, premium(uid))
            send(cid, body, k)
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
    head = f"<b>تیکت #{tid}</b>\n{DOT} کاربر: {m.from_user.first_name or '—'}\n{DOT} شناسه: <code>{uid}</code>"
    for o in OWNER_IDS:
        send(o, head, k)
        copy_to(o, m.chat.id, m.message_id)
    pop(uid)
    send(m.chat.id, f"{CHECK} پیام ثبت شد. شماره تیکت: <code>{tid}</code>", kb(back()))


def reply_msg(m: types.Message, uid: int, st: dict):
    tgt, tid = st.get("to"), st.get("ticket")
    send(tgt, f"<b>پاسخ پشتیبانی</b>\n{DOT} تیکت <code>{tid}</code>")
    copy_to(tgt, m.chat.id, m.message_id)
    if tid:
        store.close_ticket(int(tid))
    pop(uid)
    send(m.chat.id, f"{CHECK} پاسخ ارسال شد.", kb(back("admin")))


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
                r = (fwd_to(u["id"], cid, m.message_id) if mode == "forward"
                     else copy_to(u["id"], cid, m.message_id))
                if r.get("ok"):
                    ok += 1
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
        ok = send(int(st["to"]), f"<b>پیام مدیریت</b>\n\n{text}").get("ok")
        send(cid, "ارسال شد." if ok else "ناموفق.")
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
            send(cid, f"<code>{u['id']}</code>\n{u['first_name'] or '—'}\n@{u['username'] or '—'}\n"
                      f"وضعیت: {u.get('plan') or 'free'}\nحملات: {u['total_attacks']}")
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
                            "endpoints": len(ALL_APIS), "active": len(ACTIVE)}).encode()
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
            types.BotCommand("stats", "آمار کلی"),
            types.BotCommand("id", "شناسه من"),
        ])
    except Exception:
        log.exception("commands")


def main():
    log.info("%s %s │ owners=%s │ endpoints=%s", BRAND, VERSION, OWNER_IDS, len(ALL_APIS))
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
