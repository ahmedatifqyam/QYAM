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

يُحسب هذا فقط لِـ commits بعد تاريخ APP_WORK.at الحالي في app.js (أي
الفترة التي لم تُحتسب بعد)، ثم يُحدَّث extra و at و hours تلقائياً.
base و since لا يتغيّران (تقدير يدوي لما قبل بداية سجل git هذا).

الاستخدام:
  python3 tools/workhours.py            # يحسب ويحدّث app.js فعلياً
  python3 tools/workhours.py --dry-run   # يحسب ويطبع فقط، دون تعديل أي ملف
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

APP_JS = Path(__file__).resolve().parent.parent / 'app.js'
WORK_RE = re.compile(
    r"const APP_WORK = \{hours:([\d.]+), base:([\d.]+), extra:([\d.]+), at:'([\d-]+)', since:'([\d-]+)'\};"
)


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


def commit_times_since(since_iso):
    out = subprocess.check_output(
        ['git', 'log', '--pretty=format:%ad', '--date=iso-strict'],
        cwd=APP_JS.parent,
    ).decode()
    since_dt = datetime.datetime.fromisoformat(since_iso + 'T00:00:00+03:00')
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


def main():
    dry = '--dry-run' in sys.argv
    text, m, w = read_app_work()
    times = commit_times_since(w['at'])
    raw_hours, detail = cluster_hours(times)
    new_extra = round(raw_hours * (1 + BUFFER_PCT), 1)
    today = datetime.date.today().isoformat()

    print(f"commits بعد {w['at']}: {len(times)}")
    for first, last, n, h in detail:
        print(f"  جلسة {first} → {last}  ({n} commit)  ≈ {h:.2f}h")
    print(f"خام: {raw_hours:.2f}h  ·  مع هامش {int(BUFFER_PCT*100)}%: {new_extra:.1f}h")

    if not times:
        print("لا commits جديدة بعد آخر تحديث — لا شيء لتحديثه.")
        return

    new_hours = round(w['base'] + new_extra)
    new_line = (
        f"const APP_WORK = {{hours:{new_hours}, base:{int(w['base']) if w['base'] == int(w['base']) else w['base']}, "
        f"extra:{new_extra}, at:'{today}', since:'{w['since']}'}};"
    )
    print(f"\nالسطر الجديد:\n{new_line}")

    if dry:
        print("\n(dry-run: لم يُعدَّل app.js)")
        return

    new_text = text[:m.start()] + new_line + text[m.end():]
    APP_JS.write_text(new_text, encoding='utf-8')
    print(f"\nتم تحديث app.js — hours: {w['hours']} → {new_hours}")


if __name__ == '__main__':
    main()
