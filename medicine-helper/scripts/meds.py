#!/usr/bin/env python3
"""Medicine Helper: today's medicines, refills, doctor visits, a printable medicine list, calendar alarms.

Input is one JSON file: {"meds": [...], "visits": [...], "profile": {...}}

Usage:
    python3 meds.py data.json [--today YYYY-MM-DD] [--md]       overview (JSON, or plain text with --md)
    python3 meds.py data.json --refilled ID --count N [--on DATE]  picked up a refill: N pills added
    python3 meds.py data.json --counted ID --count N [--on DATE]   counted what is left in the bottle
    python3 meds.py data.json --sheet list.html [--visit ID]     printable one-page medicine list (+ visit questions)
    python3 meds.py data.json --ics medicines.ics [--days 60]    phone calendar: daily medicine alarms, refills, visits
    python3 meds.py data.json --pack 14 [--leave DATE] [--spare 3] [--md]   pills to pack for a trip
    python3 meds.py data.json --readings [--days 30] [--md]      home readings (blood pressure, sugar) for the doctor
    python3 meds.py data.json --week [--md]                      last 7 days: doses ticked and not ticked

    python3 meds.py data.json --one-call [--md]                  everything to refill soon, as one pharmacy call and one doctor call
    python3 meds.py data.json --changes [--days 90] [--md]       new, stopped and changed medicines, for the next doctor

A medicine is never assumed to be daily: "every" is daily, weekly (with "weekday": "Mon" or ["Mon", "Thu"]),
"every other day" or "every N days" (with "startedOn"). Anything unclear is listed under "unclear", not under today.
"changes" on a medicine: [{"date", "from": "5 mg", "to": "10 mg"}].
"readings" is a list of {"date", "time", "kind": "blood pressure", "value": "128/82", "unit", "note"};
"taken" is {"YYYY-MM-DD": {"medId@HH:MM": "time"}} (the dashboard's ticks).
The script only does arithmetic and layout on what the user entered. It never suggests a medicine,
a dose or a change; that is for the doctor or pharmacist.
"""
import argparse
import html
import json
import math
import re
import sys
from datetime import date, datetime, timedelta, timezone

SLOTS = [("morning", "Morning", "08:00"), ("midday", "Midday", "13:00"),
         ("evening", "Evening", "18:00"), ("bedtime", "Bedtime", "21:00")]
SLOT_ALIASES = {"am": "morning", "breakfast": "morning", "wake": "morning", "noon": "midday", "lunch": "midday",
                "afternoon": "midday", "pm": "evening", "dinner": "evening", "supper": "evening", "night": "bedtime",
                "bed": "bedtime", "hs": "bedtime"}
REFILL_DAYS = 7      # ask for a refill this many days before the last pill
VISIT_WINDOW = 30    # show visits this many days ahead


def parse_date(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def num(v, default=None):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return default


def slot_of(t):
    """'morning' / '8am' / '20:30' -> (slot key, 'HH:MM')."""
    s = str(t or "").strip().lower()
    s = SLOT_ALIASES.get(s, s)
    if not re.search(r"\d", s):  # "before breakfast", "with dinner": one clear time of day in the words
        said = {SLOT_ALIASES.get(w, w) for w in re.findall(r"[a-z]+", s) if len(w) > 3 or w == "bed"} & {k for k, _, _ in SLOTS}
        s = said.pop() if len(said) == 1 else s
    for key, _, default in SLOTS:
        if s == key:
            return key, default
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?\s*(am|pm)?", s)
    if not m:
        return None
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if m.group(3) == "pm" and h < 12:
        h += 12
    if m.group(3) == "am" and h == 12:
        h = 0
    if h > 23 or mi > 59:
        return None
    key = "morning" if h < 11 else "midday" if h < 16 else "evening" if h < 20 else "bedtime"
    return key, f"{h:02d}:{mi:02d}"


def nice_time(hhmm):
    h, m = map(int, hhmm.split(":"))
    return f"{(h % 12) or 12}{':%02d' % m if m else ''} {'AM' if h < 12 else 'PM'}"


def long(d):
    return f"{d:%a} {d:%b} {d.day}"


DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def rhythm(m):
    """How often: ("daily", 1) | ("days", N, start or None) | ("week", {0..6}) | ("ask", why). Never assumes daily."""
    every = re.sub(r"\s+", " ", str(m.get("every") or "daily").strip().lower())
    wd = m.get("weekday")
    names = [str(x) for x in wd] if isinstance(wd, list) else re.findall(r"[A-Za-z]+", str(wd or ""))
    on = {DAYS.index(x[:3].lower()) for x in names if x[:3].lower() in DAYS}
    if every in ("daily", "every day", "day", "once a day"):
        return ("week", on) if on and wd else ("daily", 1)
    if on:
        return "week", on
    if every in ("weekly", "every week", "once a week") or "week" in every:
        return "ask", "which day of the week"
    n = 2 if every in ("every other day", "alternate days", "every second day") else \
        int(re.fullmatch(r"every (\d+) days?", every)[1]) if re.fullmatch(r"every (\d+) days?", every) else None
    if n:
        return "days", n, parse_date(m.get("startedOn"))
    return "ask", f"how often (\"{m.get('every')}\")"


def due_on(m, day):
    """True, False, or None when it can't be known from what was saved."""
    r = rhythm(m)
    if r[0] == "daily":
        return True
    if r[0] == "week":
        return day.weekday() in r[1]
    if r[0] == "days" and r[2]:
        return (day - r[2]).days >= 0 and (day - r[2]).days % r[1] == 0
    return None


def active(meds):
    return [m for m in meds if (m.get("status") or "active") == "active"]


def per_day(m):
    """Pills (or units) used per day; None for as-needed medicines."""
    if m.get("asNeeded"):
        return None
    if num(m.get("perDay")):
        return num(m["perDay"])
    times = [t for t in (m.get("times") or []) if slot_of(t)]
    if not times:
        return None
    units = num(m.get("units"), 1.0) or 1.0
    r = rhythm(m)
    share = {"daily": 1, "week": len(r[1]) / 7 if r[0] == "week" else 1, "days": 1 / r[1] if r[0] == "days" else 1,
             "ask": 1 / 7 if "week" in str(m.get("every")).lower() else None}[r[0]]
    return len(times) * units * share if share else None


def no_refills(m):
    rl = m.get("refillsLeft")
    return rl is not None and num(rl, 1) <= 0


def supply(m, today):
    """Estimated pills left today, days left and dates, or None when no count was given.
    With no refills left the doctor must send a new prescription, which takes longer: a week more lead."""
    s = m.get("supply") or {}
    on_hand, counted = num(s.get("onHand")), parse_date(s.get("countedOn"))
    pd = per_day(m)
    if on_hand is None or not counted or not pd:
        return None
    left = max(on_hand - pd * max((today - counted).days, 0), 0)
    days = int(left // pd)
    out = today + timedelta(days=days)
    lead = int(num(m.get("refillDays"), REFILL_DAYS)) + (7 if no_refills(m) else 0)
    return {"left": round(left, 1), "daysLeft": days, "runsOut": out.isoformat(),
            "refillBy": (out - timedelta(days=lead)).isoformat(), "lead": lead}


FAMILY = {"vitamin", "insulin", "calcium", "potassium", "sodium", "magnesium", "iron", "ferrous", "folic", "fish", "omega", "eye", "nasal", "low"}


def norm(name):
    """First word of the name, or the first two where the first is only a family ("Vitamin D", "Insulin lispro")."""
    w = re.findall(r"[a-z0-9]+", str(name or "").lower())
    return " ".join(w[:2]) if w and w[0] in FAMILY else (w[0] if w else "")


def overview(data, today):
    meds, visits, profile = data.get("meds", []), data.get("visits", []), data.get("profile", {}) or {}
    act = active(meds)

    schedule = {k: [] for k, _, _ in SLOTS}
    as_needed, unclear = [], []
    for m in act:
        if m.get("asNeeded"):
            as_needed.append({"id": m.get("id"), "name": m.get("name"), "dose": m.get("dose"), "notes": m.get("notes", "")})
            continue
        bad = [str(t) for t in m.get("times") or [] if not slot_of(t)]
        is_due = due_on(m, today)
        if is_due is None or bad or not m.get("times"):
            r = rhythm(m)
            why = r[1] if r[0] == "ask" else "which day it was started" if is_due is None else "what time of day" + (f" (\"{', '.join(bad)}\")" if bad else "")
            unclear.append({"id": m.get("id"), "name": m.get("name"), "ask": why})
        if not is_due:
            continue
        for t in m.get("times") or []:
            st = slot_of(t)
            if st:
                schedule[st[0]].append({"id": m.get("id"), "name": m.get("name"), "strength": m.get("strength"),
                                        "dose": m.get("dose"), "time": st[1], "withFood": m.get("withFood"),
                                        "purpose": m.get("purpose")})
    slots = []
    for key, label, _ in SLOTS:
        if schedule[key]:
            items = sorted(schedule[key], key=lambda x: (x["time"], str(x["name"]).lower()))
            slots.append({"slot": key, "label": label, "meds": items})

    pharmacy = profile.get("pharmacy") or {}
    refills, remind = [], []
    for m in act:
        s = supply(m, today)
        if not s:
            continue
        rl, none_left = m.get("refillsLeft"), no_refills(m)
        state = "out" if s["daysLeft"] <= 0 else "now" if today >= parse_date(s["refillBy"]) else "ok"
        who = "doctor" if none_left else "pharmacy"
        visit = next((v for v in visits if (v.get("status") or "upcoming") == "upcoming" and parse_date(v.get("date"))
                      and today <= parse_date(v["date"]) < parse_date(s["runsOut"])), None) if none_left else None
        action = (f"No refills left: ask {visit.get('doctor') or 'the doctor'} for a new prescription at the visit on "
                  f"{long(parse_date(visit['date']))}, or call the office now" if visit else
                  "No refills left: call the doctor's office for a new prescription" if none_left else
                  f"Call {pharmacy.get('name') or 'the pharmacy'}" + (f" at {pharmacy['phone']}" if pharmacy.get("phone") else "") + " for a refill")
        r = {"id": m.get("id"), "name": m.get("name"), **s, "state": state, "call": who, "action": action,
             "refillsLeft": rl}
        refills.append(r)
        if state != "ok":
            remind.append({"why": "refill", "id": m.get("id"), "name": m.get("name"), "daysLeft": s["daysLeft"], "action": action})
    refills.sort(key=lambda r: r["daysLeft"])

    upcoming, needs_summary = [], []
    for v in visits:
        d = parse_date(v.get("date"))
        if not d:
            continue
        status = v.get("status") or "upcoming"
        if status == "upcoming" and d < today:
            needs_summary.append({"id": v.get("id"), "doctor": v.get("doctor"), "date": d.isoformat()})
        elif status == "upcoming" and (d - today).days <= VISIT_WINDOW:
            item = {"id": v.get("id"), "doctor": v.get("doctor"), "kind": v.get("kind"), "date": d.isoformat(),
                    "time": v.get("time"), "place": v.get("place"), "inDays": (d - today).days,
                    "questions": len(v.get("questions") or [])}
            upcoming.append(item)
            if item["inDays"] <= 2:
                remind.append({"why": "visit", "id": v.get("id"), "name": v.get("doctor"), "inDays": item["inDays"]})
    upcoming.sort(key=lambda v: v["date"])

    warnings = []
    seen = {}
    for m in act:
        k = norm(m.get("name"))
        if k and k in seen:
            warnings.append(f"{m.get('name')} is on the list twice (also as {seen[k]}). Ask the pharmacist if both are meant.")
        seen.setdefault(k, m.get("name"))
    missing = [m.get("name") for m in act if not m.get("purpose")]
    if missing:
        warnings.append("What is each of these for? " + ", ".join(missing) + ". Ask at the next visit or pharmacy call.")

    return {"today": today.isoformat(), "unclear": unclear, "slots": slots, "asNeeded": as_needed, "refills": refills,
            "visits": upcoming, "needsSummary": needs_summary, "warnings": warnings, "remind": remind,
            "counts": {"active": len(act), "stopped": len(meds) - len(act)}}


def md(r, profile):
    who = (profile or {}).get("name")
    t = parse_date(r["today"])
    out = [f"Medicines for {who}, {long(t)}" if who else f"Today, {long(t)}", ""]
    for s in r["refills"]:
        if s["state"] == "out":
            out.append(f"OUT: {s['name']} has run out. {s['action']} today.")
        elif s["state"] == "now":
            out.append(f"Refill: {s['name']} has about {s['daysLeft']} days left (runs out {long(parse_date(s['runsOut']))}). {s['action']}.")
    for v in r["needsSummary"]:
        out.append(f"How did the visit with {v['doctor']} go on {long(parse_date(v['date']))}? Tell me what the doctor said.")
    if len(out) > 2:
        out.append("")
    for s in r["slots"]:
        out.append(s["label"].upper())
        for m in s["meds"]:
            bits = [m["name"]] + [x for x in (m.get("strength"), m.get("dose")) if x]
            extra = [nice_time(m["time"])]
            if m.get("withFood") is True:
                extra.append("with food")
            elif m.get("withFood") is False:
                extra.append("empty stomach")
            if m.get("purpose"):
                extra.append(f"for {m['purpose']}")
            out.append(f"  [ ] {' '.join(bits)}  ({', '.join(extra)})")
        out.append("")
    if r["unclear"]:
        out.append("NOT SURE, check the label before taking:")
        out += [f"  {m['name']}: {m['ask']}?" for m in r["unclear"]] + [""]
    if r["asNeeded"]:
        out.append("ONLY WHEN NEEDED: " + "; ".join(f"{m['name']}" + (f" ({m['dose']})" if m.get("dose") else "") for m in r["asNeeded"]))
        out.append("")
    for v in r["visits"]:
        when = "today" if v["inDays"] == 0 else "tomorrow" if v["inDays"] == 1 else f"in {v['inDays']} days"
        line = f"Doctor visit: {v['doctor']}" + (f" ({v['kind']})" if v.get("kind") else "") + f", {long(parse_date(v['date']))}"
        line += (f" at {nice_time(slot_of(v['time'])[1])}" if v.get("time") and slot_of(v["time"]) else "") + f", {when}."
        line += f" {v['questions']} questions ready." if v["questions"] else " No questions written yet."
        out.append(line)
    ok = [s for s in r["refills"] if s["state"] == "ok"]
    if ok:
        out.append("Enough medicine: " + ", ".join(f"{s['name']} ({s['daysLeft']} days)" for s in ok) + ".")
    for w in r["warnings"]:
        out.append(f"Note: {w}")
    return "\n".join(out).rstrip() + "\n"


def refilled(data, mid, count, on, counted_only):
    m = next((x for x in data.get("meds", []) if x.get("id") == mid), None)
    if not m:
        sys.exit(f"no medicine with id {mid!r}")
    s = supply(m, on)
    left = 0 if counted_only or not s else s["left"]
    m["supply"] = {"onHand": round(left + count, 1), "countedOn": on.isoformat()}
    if not counted_only:
        m["lastRefill"] = on.isoformat()
        if m.get("refillsLeft") is not None and num(m["refillsLeft"]) is not None:
            m["refillsLeft"] = max(int(num(m["refillsLeft"])) - 1, 0)
    return {"item": m, "supply": supply(m, on)}


def pack(data, days, leave, spare):
    """Pills for the trip plus spare days, against what will be left on the day they leave."""
    out = []
    for m in active(data.get("meds", [])):
        pd = per_day(m)
        if not pd:
            out.append({"id": m.get("id"), "name": m.get("name"), "need": None, "have": None, "short": None})
            continue
        units = num(m.get("units"), 1.0) or 1.0
        need = math.ceil(pd * (days + spare) / units - 1e-9) * units  # whole doses
        s = supply(m, leave)
        have = s["left"] if s else None
        out.append({"id": m.get("id"), "name": m.get("name"), "strength": m.get("strength"), "need": round(need, 1), "have": have,
                    "short": None if have is None else max(round(need - have, 1), 0), "noRefills": no_refills(m)})
    return {"days": days, "spare": spare, "leave": leave.isoformat(), "meds": out}


def pack_md(r):
    leave = parse_date(r["leave"])
    out = [f"Packing for {r['days']} days, leaving {long(leave)} (with {r['spare']} spare days)", ""]
    for m in r["meds"]:
        name = " ".join(x for x in (m["name"], m.get("strength")) if x)
        if m["need"] is None:
            out.append(f"  [ ] {name}: only when needed. Bring what you usually keep.")
            continue
        line = f"  [ ] {name}: pack {m['need']:g}"
        if m["have"] is None:
            line += ". Count the bottle to be sure you have enough."
        elif m["short"]:
            line += f". You will have {m['have']:g}, so get {m['short']:g} more before {long(leave)}. " + \
                ("No refills left: call the doctor's office now." if m["noRefills"] else "Call the pharmacy now and say you are travelling.")
        out.append(line)
    return "\n".join(out + ["", "Keep medicines in your hand bag, in their labelled bottles, with your printed list."]) + "\n"


def one_call(data, today, ahead=14):
    """Everything to refill in the next two weeks, sorted into one pharmacy call and one doctor call."""
    p = data.get("profile") or {}
    rows = [r for r in overview(data, today)["refills"] if r["state"] != "ok" or r["daysLeft"] <= r["lead"] + ahead]
    strength = {m.get("id"): m.get("strength") for m in data.get("meds", [])}
    calls = []
    for who in ("pharmacy", "doctor"):
        items = [{"id": r["id"], "name": " ".join(x for x in (r["name"], strength.get(r["id"])) if x), "daysLeft": r["daysLeft"]} for r in rows if r["call"] == who]
        if items:
            c = p.get("pharmacy") or {} if who == "pharmacy" else next((x for x in p.get("doctors") or [] if isinstance(x, dict)), {})
            calls.append({"call": who, "name": c.get("name"), "phone": c.get("phone"), "items": items, "today": any(i["daysLeft"] <= 7 for i in items)})
    return {"calls": calls}


def one_call_md(r):
    if not r["calls"]:
        return "Nothing to refill in the next two weeks.\n"
    out = []
    for c in r["calls"]:
        who = c["name"] or ("the pharmacy" if c["call"] == "pharmacy" else "the doctor's office")
        out += [f"Call {who}{' at ' + c['phone'] if c['phone'] else ''}" + (" today." if c["today"] else " this week."),
                'Say: "I would like to ' + ("refill" if c["call"] == "pharmacy" else "get new prescriptions for") + " these, and pick them up together if you can.\""]
        out += [f"  [ ] {i['name']} (about {i['daysLeft']} days left)" for i in c["items"]] + [""]
    return "\n".join(out + ["If the pharmacy says it is too early for one, ask which day they can fill it."]) + "\n"


def changes(data, today, days):
    """What is new, stopped or changed since a date, for the next doctor. Only what was saved."""
    since = today - timedelta(days=days)
    hit = lambda s: parse_date(s) and since < parse_date(s) <= today
    meds, name = data.get("meds", []), lambda m: " ".join(x for x in (m.get("name"), m.get("strength")) if x)
    return {"since": since.isoformat(),
            "started": [{"name": name(m), "on": m["startedOn"], "by": m.get("prescriber")} for m in active(meds) if hit(m.get("startedOn"))],
            "stopped": [{"name": name(m), "on": m["stoppedOn"]} for m in meds if (m.get("status") == "stopped") and hit(m.get("stoppedOn"))],
            "changed": [{"name": m.get("name"), "on": c.get("date"), "from": c.get("from"), "to": c.get("to")}
                        for m in meds for c in m.get("changes") or [] if hit(c.get("date"))]}


def changes_md(r):
    out = [f"Medicine changes since {long(parse_date(r['since']))}", ""]
    out += [f"  NEW: {x['name']}, {long(parse_date(x['on']))}" + (f", from {x['by']}" if x["by"] else "") for x in r["started"]]
    out += [f"  STOPPED: {x['name']}, {long(parse_date(x['on']))}" for x in r["stopped"]]
    out += [f"  CHANGED: {x['name']}, from {x['from']} to {x['to']}, {long(parse_date(x['on']))}" for x in r["changed"]]
    if len(out) == 2:
        out.append("  No changes saved.")
    return "\n".join(out + ["", "Show this to every doctor, so they all work from the same list."]) + "\n"


def readings(data, today, days):
    """Grouped and averaged only. What a number means is for the doctor."""
    start, kinds = today - timedelta(days=days), {}
    for x in data.get("readings") or []:
        when = parse_date(x.get("date"))
        if when and start < when <= today:
            kinds.setdefault(str(x.get("kind") or "reading").lower(), []).append(x)
    out = []
    for kind, rows in sorted(kinds.items()):
        rows.sort(key=lambda x: (str(x.get("date")), str(x.get("time") or "")))
        parts = [[num(p) for p in str(x.get("value", "")).split("/")] for x in rows]
        good = [p for p in parts if p and None not in p and len(p) == len(parts[0])]
        cols = list(zip(*good))
        show = lambda f: "/".join(f"{f(c):g}" for c in cols) if cols else None
        out.append({"kind": kind, "unit": next((x["unit"] for x in rows if x.get("unit")), ""), "count": len(rows),
                    "average": show(lambda c: round(sum(c) / len(c))), "lowest": show(min), "highest": show(max), "rows": rows})
    return {"days": days, "kinds": out}


def readings_md(r):
    if not r["kinds"]:
        return f"No readings saved in the last {r['days']} days.\n"
    out = [f"Home readings, last {r['days']} days", ""]
    for k in r["kinds"]:
        out += [f"{k['kind'].upper()}{' (' + k['unit'] + ')' if k['unit'] else ''}: {k['count']} readings"
                + (f", average {k['average']}, lowest {k['lowest']}, highest {k['highest']}" if k["average"] else "")]
        out += [f"  {long(parse_date(x['date']))}{' ' + str(x['time']) if x.get('time') else ''}: {x.get('value')}"
                + (f" ({x['note']})" if x.get("note") else "") for x in k["rows"]] + [""]
    return "\n".join(out + ["Show this to the doctor. They will say what the numbers mean for you."]) + "\n"


def week(data, today):
    """Ticks for the 7 days before today. A dose with no tick may still have been taken."""
    taken, meds = data.get("taken") or {}, []
    days = [today - timedelta(days=i) for i in range(7, 0, -1)]
    used = [x for x in days if taken.get(x.isoformat())]
    for m in active(data.get("meds", [])):
        if m.get("asNeeded") or due_on(m, today) is None:
            continue  # which days were due isn't known
        times = [slot_of(t)[1] for t in m.get("times") or [] if slot_of(t)]
        since = parse_date(m.get("startedOn"))
        due = [(x, t) for x in used for t in times if (not since or x >= since) and due_on(m, x)]
        missed = [f"{long(x)}, {nice_time(t)}" for x, t in due if f"{m.get('id')}@{t}" not in taken[x.isoformat()]]
        if due:
            meds.append({"id": m.get("id"), "name": m.get("name"), "due": len(due), "ticked": len(due) - len(missed), "notTicked": missed})
    return {"daysTicked": len(used), "daysNotUsed": [x.isoformat() for x in days if x not in used], "meds": meds}


def week_md(r):
    if not r["daysTicked"]:
        return "No pills were ticked in the last 7 days, so there is nothing to add up yet.\n"
    out = ["Your last 7 days", ""]
    for m in r["meds"]:
        out.append(f"  {m['name']}: {m['ticked']} of {m['due']} ticked" + (f". Not ticked: {'; '.join(m['notTicked'])}" if m["notTicked"] else ""))
    if r["daysNotUsed"]:
        out += ["", f"Days with no ticks at all (not counted): {', '.join(long(parse_date(x)) for x in r['daysNotUsed'])}."]
    return "\n".join(out + ["", "Not ticked may only mean you forgot to tap. Do not take extra to catch up."]) + "\n"


CSS = """
@page { size: letter; margin: 0.5in }
body { font-family: Arial, Helvetica, sans-serif; font-size: 15pt; color: #000; margin: 0 }
h1 { font-size: 22pt; margin: 0 0 4pt } h2 { font-size: 15pt; margin: 14pt 0 4pt; border-bottom: 2px solid #000 }
.meta { font-size: 12pt } table { width: 100%; border-collapse: collapse; font-size: 13pt }
th, td { border: 1px solid #000; padding: 5pt 6pt; text-align: left; vertical-align: top } th { background: #eee }
.big { font-size: 15pt; font-weight: bold } ol li { margin: 4pt 0 } .small { font-size: 10pt; color: #333 }
.q { border-bottom: 1px solid #999; min-height: 20pt }
"""


def sheet(data, today, visit_id=None):
    p, e = data.get("profile", {}) or {}, html.escape
    act = active(data.get("meds", []))
    rows = []
    for m in sorted(act, key=lambda x: str(x.get("name", "")).lower()):
        when = "As needed" if m.get("asNeeded") else ", ".join(nice_time(slot_of(t)[1]) for t in m.get("times") or [] if slot_of(t))
        rh = rhythm(m)
        if rh[0] == "week":
            when += " (" + ", ".join(DAYS[i].capitalize() for i in sorted(rh[1])) + " only)"
        elif rh[0] != "daily" and not m.get("asNeeded"):
            when += f" ({m.get('every')})"
        food = {True: "with food", False: "empty stomach"}.get(m.get("withFood"), "")
        rows.append(f"<tr><td class=big>{e(str(m.get('name', '')))}</td><td>{e(str(m.get('strength') or ''))}</td>"
                    f"<td>{e(str(m.get('dose') or ''))}</td><td>{e(when)}</td><td>{e(str(m.get('purpose') or ''))}</td>"
                    f"<td>{e(str(m.get('prescriber') or ''))}</td><td>{e(food)}</td></tr>")
    def line(label, v):
        return f"<p><b>{label}:</b> {e(v)}</p>" if v else ""
    def contact(c):
        if isinstance(c, dict):
            return " · ".join(x for x in (c.get("name"), c.get("kind"), c.get("phone")) if x)
        return str(c or "")
    parts = [f"<!doctype html><meta charset=utf-8><title>Medicine list {e(str(p.get('name', '')))}</title><style>{CSS}</style>",
             f"<h1>Medicine list{': ' + e(p['name']) if p.get('name') else ''}</h1>",
             f"<p class=meta>Updated {today:%B} {today.day}, {today.year}" + (f" · Born {e(str(p['born']))}" if p.get("born") else "") + "</p>",
             line("Allergies", ", ".join(p.get("allergies") or []) or "None known" if "allergies" in p else ""),
             line("Health conditions", ", ".join(p.get("conditions") or [])),
             "<h2>Medicines I take</h2>",
             "<table><tr><th>Medicine</th><th>Strength</th><th>How much</th><th>When</th><th>For</th><th>Prescribed by</th><th>Notes</th></tr>",
             "".join(rows) or "<tr><td colspan=7>No medicines saved yet.</td></tr>", "</table>"]
    stopped = [m for m in data.get("meds", []) if (m.get("status") or "active") == "stopped"]
    if stopped:
        parts.append("<p><b>Stopped:</b> " + e(", ".join(f"{m.get('name')}" + (f" ({m.get('stoppedOn')})" if m.get("stoppedOn") else "") for m in stopped)) + "</p>")
    v = next((x for x in data.get("visits", []) if x.get("id") == visit_id), None) if visit_id else None
    if visit_id and not v:
        sys.exit(f"no visit with id {visit_id!r}")
    if v:
        d = parse_date(v.get("date"))
        parts.append(f"<h2>Questions for {e(str(v.get('doctor') or 'the doctor'))}" + (f", {d:%B} {d.day}" if d else "") + "</h2>")
        if v.get("reason"):
            parts.append(line("Why I'm coming", v["reason"]))
        qs = v.get("questions") or []
        parts.append("<ol>" + "".join(f"<li>{e(str(q))}<div class=q></div></li>" for q in qs) + "</ol>" if qs else "<p>(No questions written yet.)</p>")
        parts.append("<p><b>What the doctor said:</b></p><div class=q></div><div class=q></div><div class=q></div>")
    docs = [contact(c) for c in p.get("doctors") or []]
    parts.append("<h2>Contacts</h2>" + line("Doctors", "; ".join(d for d in docs if d)) +
                 line("Pharmacy", contact(p.get("pharmacy"))) + line("Family to call", contact(p.get("family"))) +
                 line("Insurance", p.get("insurance") or ""))
    parts.append("<p class=small>Made from the list this person keeps. Please check it with them; tell them about any change.</p>")
    return "\n".join(x for x in parts if x)


def _t(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics(data, today, days):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    ev = []
    def add(uid, start, summary, desc="", rrule=None, alarm="PT0M", all_day=False):
        e = ["BEGIN:VEVENT", f"UID:{uid}@medicine-helper", f"DTSTAMP:{stamp}"]
        if all_day:
            e += [f"DTSTART;VALUE=DATE:{start:%Y%m%d}", f"DTEND;VALUE=DATE:{start + timedelta(days=1):%Y%m%d}"]
        else:
            e += [f"DTSTART:{start:%Y%m%dT%H%M%S}", f"DTEND:{start + timedelta(minutes=10):%Y%m%dT%H%M%S}"]
        if rrule:
            e.append(f"RRULE:{rrule}")
        e += [f"SUMMARY:{_t(summary)}"] + ([f"DESCRIPTION:{_t(desc)}"] if desc else [])
        e += ["BEGIN:VALARM", "ACTION:DISPLAY", f"DESCRIPTION:{_t(summary)}", f"TRIGGER:{alarm}", "END:VALARM", "END:VEVENT"]
        ev.extend(e)
    # one event per time of day, listing every medicine due then
    r = overview(data, today)
    by_time = {}
    for m in active(data.get("meds", [])):
        if m.get("asNeeded"):
            continue
        rh = rhythm(m)
        first = next((today + timedelta(days=i) for i in range(60) if due_on(m, today + timedelta(days=i))), None)
        if not first:
            continue  # no alarm until we know which days: a wrong daily alarm could mean an overdose
        rule = "FREQ=DAILY" if rh[0] == "daily" else f"FREQ=DAILY;INTERVAL={rh[1]}" if rh[0] == "days" else \
            "FREQ=WEEKLY;BYDAY=" + ",".join(DAYS[i][:2].upper() for i in sorted(rh[1]))
        for t in m.get("times") or []:
            st = slot_of(t)
            if st:
                by_time.setdefault((st[1], rule, first), []).append(" ".join(x for x in (m.get("name"), m.get("dose")) if x))
    for (hhmm, rule, first), names in sorted(by_time.items()):
        h, mi = map(int, hhmm.split(":"))
        start = datetime(first.year, first.month, first.day, h, mi)
        add(f"med-{hhmm.replace(':', '')}-{re.sub('[^A-Z0-9]', '', rule.replace('FREQ', ''))}-{first:%d}", start, "Medicines: " + ", ".join(sorted(names)),
            "Mark them taken on your Medicine Helper page.", rule)
    for s in r["refills"]:
        d = max(parse_date(s["refillBy"]), today)
        add(f"refill-{s['id']}-{s['refillBy']}", d, f"Refill {s['name']}", s["action"], alarm="PT9H", all_day=True)
    for v in data.get("visits", []):
        d = parse_date(v.get("date"))
        if not d or (v.get("status") or "upcoming") != "upcoming" or d < today or (d - today).days > days:
            continue
        st = slot_of(v.get("time")) if v.get("time") else None
        where = f" at {v['place']}" if v.get("place") else ""
        desc = "Bring your medicine list and your questions." + (" Questions: " + " | ".join(v["questions"]) if v.get("questions") else "")
        if st:
            h, mi = map(int, st[1].split(":"))
            add(f"visit-{v.get('id')}", datetime(d.year, d.month, d.day, h, mi), f"Doctor: {v.get('doctor')}{where}", desc, alarm="-P1D")
        else:
            add(f"visit-{v.get('id')}", d, f"Doctor: {v.get('doctor')}{where}", desc, alarm="-PT15H", all_day=True)
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//medicine-helper-skill//EN", "CALSCALE:GREGORIAN",
             "X-WR-CALNAME:Medicines"] + ev + ["END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file")
    ap.add_argument("--today")
    ap.add_argument("--md", action="store_true")
    ap.add_argument("--refilled")
    ap.add_argument("--counted")
    ap.add_argument("--count", type=float)
    ap.add_argument("--on")
    ap.add_argument("--sheet")
    ap.add_argument("--visit")
    ap.add_argument("--ics")
    ap.add_argument("--days", type=int)
    ap.add_argument("--pack", type=int, metavar="DAYS")
    ap.add_argument("--leave")
    ap.add_argument("--spare", type=int, default=3)
    ap.add_argument("--readings", action="store_true")
    ap.add_argument("--week", action="store_true")
    ap.add_argument("--one-call", action="store_true")
    ap.add_argument("--changes", action="store_true")
    a = ap.parse_args(argv)
    with open(a.file, encoding="utf-8") as f:
        data = json.load(f)
    today = parse_date(a.today) if a.today else date.today()
    if not today:
        sys.exit("--today must be YYYY-MM-DD")
    if a.refilled or a.counted:
        if a.count is None:
            sys.exit("--count N is required")
        on = parse_date(a.on) if a.on else today
        print(json.dumps(refilled(data, a.refilled or a.counted, a.count, on, bool(a.counted)), indent=2))
        return 0
    if a.one_call or a.changes:
        r, show = (one_call(data, today), one_call_md) if a.one_call else (changes(data, today, a.days or 90), changes_md)
        print(show(r) if a.md else json.dumps(r, indent=2))
        return 0
    if a.pack or a.readings or a.week:
        leave = parse_date(a.leave) if a.leave else today
        if not leave:
            sys.exit("--leave must be YYYY-MM-DD")
        r, show = (pack(data, a.pack, leave, a.spare), pack_md) if a.pack else \
            (readings(data, today, a.days or 30), readings_md) if a.readings else (week(data, today), week_md)
        print(show(r) if a.md else json.dumps(r, indent=2))
        return 0
    if a.sheet:
        with open(a.sheet, "w", encoding="utf-8") as f:
            f.write(sheet(data, today, a.visit))
        print(f"wrote {a.sheet}")
        return 0
    if a.ics:
        with open(a.ics, "w", encoding="utf-8", newline="") as f:
            f.write(ics(data, today, a.days or 60))
        print(f"wrote {a.ics}")
        return 0
    r = overview(data, today)
    print(md(r, data.get("profile")) if a.md else json.dumps(r, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
