#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
حساب ساعات العمل الفعلية من سجل git وتحديث APP_WORK في app.js تلقائياً.

الفكرة: كل Commit يُعتبر "دليل عمل" وقتها معروف. نجمع الـ commits المتقاربة
زمنياً (أقل من GAP_HOURS بينها) في "جلسة عمل" واحدة، ونحسب مدة الجلسة من
أول commit فيها لآخر واحد + هامش (PAD_HOURS) يمثّل الوقت قبل أول commit
وبعد آخر واحد (تفكير، اختبار، محادثة لم تُسجَّل commit وقتها). الجلسة
ذات الـ commit الواحد تُحسب بحد أدنى MIN_SESSION حتى لا تكون صفراً.
على المجموع الخام نضيف BUFFER_PCT (افتراضياً 25%) تقديراً لوقت التجربة
والمحادثة الذي لا يظهر في commits إطلاقاً (قراءة، نقاش، فحص بالمتصفح...).

يُحسب هذا فقط لِـ commits بعد لحظة APP_WORK.at الحالية في app.js (أي
الفترة التي لم تُحتسب بعد)، والناتج يُضاف تراكمياً فوق extra الحالي
(لا يستبدله) — فتشغيل السكربت أكثر من مرة في نفس اليوم آمن ولا يُعيد
احتساب ما سبق احتسابه. at تُحفظ بدقة اللحظة (لا باليوم فقط) لنفس السبب.
base و since لا يتغيّران (تقدير يدوي لما قبل بداية سجل git هذا).

الاستخدام:
  python3 tools/workhours.py            # يحسب ويحدّث app.js فعلياً
  python3 tools/workhours.py --dry-run   # يحسب ويطبع فقط، دون تعديل أي ملف

ملاحظة أمان: قبل أي حساب يتحقق السكربت أن النسخة المحلية ليست shallow clone
(تاريخ git مبتور)، ويستكمل التاريخ الكامل تلقائياً إن لزم. نسخة مبتورة كانت
سبب عدّ غير صحيح لساعات العمل في وقت سابق (رأت آخر عدة commits فقط بدل كل
التاريخ منذ آخر تحديث)، فتوقّف التنفيذ بدل إعطاء رقم خاطئ إن تعذّر الاستكمال.
"""
import re
import subprocess
import sys
import datetime
from pathlib import Path

GAP_HOURS = 2.0
PAD_HOURS = 0.5
MIN_SESSION_HOURS = 0.75
BUFFER_PCT = 0.25
TZ = datetime.timezone(datetime.timedelta(hours=3))  # توقيت الكويت

APP_JS = Path(__file__).resolve().parent.parent / 'app.js'
WORK_RE = re.compile(
    r"const APP_WORK = \{hours:([\d.]+), base:([\d.]+), extra:([\d.]+), "
    r"at:'([\d:T+\-]+)', since:'([\d-]+)'\};"
)


def parse_at(at_str):
    # يقبل صيغة يوم فقط (توافقاً مع القيم القديمة) أو لحظة كاملة
    if 'T' in at_str:
        return datetime.datetime.fromisoformat(at_str)
    return datetime.datetime.fromisoformat(at_str + 'T00:00:00').replace(tzinfo=TZ)


def read_app_work():
    text = APP_JS.read_text(encoding='utf-8')
    m = WORK_RE.search(text)
    if not m:
        sys.exit("تعذّر العثور على سطر APP_WORK في app.js — تحقق من الصيغة.")
    hours, base, extra, at, since = m.groups()
    return text, m, {
        'hours': float(hours), 'base': float(base), 'extra': float(extra),
        'at': at, 'since': since,
    }


def ensure_full_history():
    """
    يتأكد أن النسخة المحلية ليست shallow clone (مبتورة التاريخ). نسخة مبتورة
    تعني أن git log يرى آخر N commit فقط، فيُحسَب العمل من نقطة بداية خاطئة
    (أحدث بكثير من since_dt الحقيقية) ويُقصَّر الناتج بشدة دون أي تحذير ظاهر —
    هذا بالضبط ما حدث مرة سابقة وتسبّب في عدّ عدة أسابيع عمل كأنها ساعات قليلة.
    """
    is_shallow = subprocess.check_output(
        ['git', 'rev-parse', '--is-shallow-repository'], cwd=APP_JS.parent,
    ).decode().strip()
    if is_shallow == 'true':
        print("تحذير: المستودع المحلي مبتور (shallow clone) — يُستكمل التاريخ الكامل أولاً...")
        try:
            subprocess.check_call(
                ['git', 'fetch', '--unshallow', 'origin'], cwd=APP_JS.parent,
            )
        except subprocess.CalledProcessError:
            sys.exit(
                "تعذّر استكمال تاريخ git الكامل (fetch --unshallow فشل). "
                "لا يمكن حساب ساعات العمل بأمان من نسخة مبتورة — أوقفتُ التنفيذ "
                "بدل إعطاء رقم قد يكون ناقصاً بشدة."
            )
        still_shallow = subprocess.check_output(
            ['git', 'rev-parse', '--is-shallow-repository'], cwd=APP_JS.parent,
        ).decode().strip()
        if still_shallow == 'true':
            sys.exit("ما زال المستودع مبتوراً بعد محاولة unshallow — توقّف التنفيذ احتياطاً.")
        print("تم: المستودع الآن يحتوي على التاريخ الكامل.")


def commit_times_since(since_dt):
    ensure_full_history()
    out = subprocess.check_output(
        ['git', 'log', '--pretty=format:%ad', '--date=iso-strict'],
        cwd=APP_JS.parent,
    ).decode()
    times = [datetime.datetime.fromisoformat(l) for l in out.splitlines() if l.strip()]
    times = [t for t in times if t > since_dt]
    return sorted(times)


def cluster_hours(times):
    if not times:
        return 0.0, []
    gap = datetime.timedelta(hours=GAP_HOURS)
    clusters = [[times[0]]]
    for t in times[1:]:
        if t - clusters[-1][-1] <= gap:
            clusters[-1].append(t)
        else:
            clusters.append([t])
    total = 0.0
    detail = []
    for c in clusters:
        span_h = (c[-1] - c[0]).total_seconds() / 3600
        session_h = max(MIN_SESSION_HOURS, span_h + PAD_HOURS)
        total += session_h
        detail.append((c[0], c[-1], len(c), session_h))
    return total, detail


def fmt_num(v):
    return str(int(v)) if v == int(v) else str(v)


def main():
    dry = '--dry-run' in sys.argv
    text, m, w = read_app_work()
    since_dt = parse_at(w['at'])
    times = commit_times_since(since_dt)
    raw_hours, detail = cluster_hours(times)
    added_extra = round(raw_hours * (1 + BUFFER_PCT), 1)

    print(f"commits بعد {since_dt.isoformat()}: {len(times)}")
    for first, last, n, h in detail:
        print(f"  جلسة {first} → {last}  ({n} commit)  ≈ {h:.2f}h")
    print(f"خام: {raw_hours:.2f}h  ·  مع هامش {int(BUFFER_PCT*100)}%: +{added_extra:.1f}h")

    if not times:
        print("لا commits جديدة بعد آخر تحديث — لا شيء لتحديثه.")
        return

    new_extra = round(w['extra'] + added_extra, 1)
    now = datetime.datetime.now(TZ).replace(microsecond=0).isoformat()
    new_hours = round(w['base'] + new_extra)
    new_line = (
        f"const APP_WORK = {{hours:{new_hours}, base:{fmt_num(w['base'])}, "
        f"extra:{new_extra}, at:'{now}', since:'{w['since']}'}};"
    )
    print(f"\nextra: {w['extra']} → {new_extra}  (تراكمي، لا استبدال)")
    print(f"السطر الجديد:\n{new_line}")

    if dry:
        print("\n(dry-run: لم يُعدَّل app.js)")
        return

    new_text = text[:m.start()] + new_line + text[m.end():]
    APP_JS.write_text(new_text, encoding='utf-8')
    print(f"\nتم تحديث app.js — hours: {w['hours']} → {new_hours}")


if __name__ == '__main__':
    main()
