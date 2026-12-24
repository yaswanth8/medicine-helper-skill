"""Tests for the medicine-helper scripts. Run: python3 -m unittest discover -s tests -v"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "medicine-helper" / "scripts" / "meds.py"
SAMPLE = ROOT / "evals" / "files" / "meds.json"


def run(*args):
    p = subprocess.run([sys.executable, "-I", str(SCRIPT), *map(str, args)], capture_output=True, text=True)
    if p.returncode:
        raise AssertionError(p.stderr or p.stdout)
    return p.stdout


def write(data):
    f = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
    json.dump(data, f)
    f.close()
    return f.name


def report(meds, visits=None, today="2026-12-16", profile=None):
    return json.loads(run(write({"meds": meds, "visits": visits or [], "profile": profile or {}}), "--today", today))


class Today(unittest.TestCase):
    def test_slots_and_times(self):
        r = report([{"id": "a", "name": "A", "times": ["morning", "9pm"]},
                    {"id": "b", "name": "B", "times": ["7:30am"]},
                    {"id": "c", "name": "C", "times": ["lunch"]}])
        self.assertEqual([s["slot"] for s in r["slots"]], ["morning", "midday", "bedtime"])
        self.assertEqual([m["time"] for m in r["slots"][0]["meds"]], ["07:30", "08:00"])
        self.assertEqual(r["slots"][2]["meds"][0]["time"], "21:00")

    def test_weekly_only_on_its_day(self):
        med = {"id": "w", "name": "Alendronate", "times": ["morning"], "every": "weekly", "weekday": "Sunday"}
        self.assertFalse(report([med], today="2026-12-16")["slots"])  # a Wednesday
        self.assertTrue(report([med], today="2026-12-20")["slots"])   # a Sunday

    def test_as_needed_and_stopped(self):
        r = report([{"id": "t", "name": "Tylenol", "asNeeded": True},
                    {"id": "s", "name": "Old", "times": ["morning"], "status": "stopped"}])
        self.assertEqual(r["asNeeded"][0]["name"], "Tylenol")
        self.assertFalse(r["slots"])
        self.assertEqual(r["counts"], {"active": 1, "stopped": 1})


class Refills(unittest.TestCase):
    def test_days_left_and_pharmacy_call(self):
        r = report([{"id": "m", "name": "Metformin", "times": ["morning", "evening"], "refillsLeft": 2,
                     "supply": {"onHand": 60, "countedOn": "2026-11-20"}}],
                   profile={"pharmacy": {"name": "CVS", "phone": "555-1"}})
        f = r["refills"][0]
        self.assertEqual((f["daysLeft"], f["runsOut"], f["state"], f["call"]), (4, "2026-12-20", "now", "pharmacy"))
        self.assertIn("CVS at 555-1", f["action"])
        self.assertEqual(r["remind"][0]["why"], "refill")

    def test_no_refills_means_doctor_and_earlier(self):
        med = {"id": "a", "name": "Amlodipine", "times": ["morning"], "refillsLeft": 0, "supply": {"onHand": 30, "countedOn": "2026-11-25"}}
        f = report([med])["refills"][0]
        self.assertEqual((f["daysLeft"], f["lead"], f["state"], f["call"]), (9, 14, "now", "doctor"))
        f = report([med], visits=[{"id": "v", "doctor": "Dr. Patel", "date": "2026-12-22"}])["refills"][0]
        self.assertIn("ask Dr. Patel", f["action"])

    def test_out_and_ok(self):
        r = report([{"id": "x", "name": "X", "times": ["morning"], "supply": {"onHand": 5, "countedOn": "2026-12-01"}},
                    {"id": "y", "name": "Y", "times": ["morning"], "supply": {"onHand": 90, "countedOn": "2026-12-01"}}])
        self.assertEqual([f["state"] for f in r["refills"]], ["out", "ok"])

    def test_no_count_no_refill_tracking(self):
        self.assertFalse(report([{"id": "v", "name": "Vitamin D", "times": ["morning"]}])["refills"])

    def test_refilled_and_counted(self):
        f = write({"meds": [{"id": "m", "name": "M", "times": ["morning", "evening"], "refillsLeft": 2,
                             "supply": {"onHand": 60, "countedOn": "2026-11-20"}}]})
        r = json.loads(run(f, "--refilled", "m", "--count", 60, "--on", "2026-12-16"))
        self.assertEqual(r["item"]["supply"], {"onHand": 68.0, "countedOn": "2026-12-16"})
        self.assertEqual(r["item"]["refillsLeft"], 1)
        r = json.loads(run(f, "--counted", "m", "--count", 23, "--on", "2026-12-16"))
        self.assertEqual(r["item"]["supply"]["onHand"], 23)
        self.assertEqual(r["item"]["refillsLeft"], 2)


class Visits(unittest.TestCase):
    def test_upcoming_and_needs_summary(self):
        r = report([], visits=[{"id": "a", "doctor": "Dr. A", "date": "2026-12-17", "questions": ["q"]},
                               {"id": "b", "doctor": "Dr. B", "date": "2026-12-10"},
                               {"id": "c", "doctor": "Dr. C", "date": "2026-12-01", "status": "done"},
                               {"id": "d", "doctor": "Dr. D", "date": "2027-03-01"}])
        self.assertEqual([v["id"] for v in r["visits"]], ["a"])
        self.assertEqual(r["visits"][0]["questions"], 1)
        self.assertEqual([v["id"] for v in r["needsSummary"]], ["b"])
        self.assertEqual(r["remind"][0]["why"], "visit")

    def test_warnings(self):
        r = report([{"id": "a", "name": "Metformin", "times": ["morning"], "purpose": "sugar"},
                    {"id": "b", "name": "Metformin ER", "times": ["evening"], "purpose": "sugar"},
                    {"id": "c", "name": "Mystery", "times": ["morning"]}])
        self.assertTrue(any("twice" in w for w in r["warnings"]))
        self.assertTrue(any("Mystery" in w for w in r["warnings"]))


class Outputs(unittest.TestCase):
    def test_md(self):
        out = run(SAMPLE, "--today", "2026-12-16", "--md")
        self.assertIn("Medicines for Lakshmi", out)
        self.assertIn("MORNING", out)
        self.assertIn("No refills left", out)
        self.assertIn("Dr. Patel", out)

    def test_sheet_escapes_and_lists(self):
        d = json.loads(SAMPLE.read_text())
        d["meds"].append({"id": "x", "name": "<b>Bad</b>", "times": ["morning"]})
        out = Path(tempfile.mkdtemp()) / "list.html"
        run(write(d), "--today", "2026-12-16", "--sheet", out, "--visit", "patel-2026-12-22")
        h = out.read_text()
        self.assertIn("Medicine list: Lakshmi", h)
        self.assertIn("Penicillin", h)
        self.assertIn("&lt;b&gt;Bad", h)
        self.assertIn("feet feel numb", h)
        self.assertIn("555-310-7788", h)

    def test_ics(self):
        out = Path(tempfile.mkdtemp()) / "m.ics"
        run(SAMPLE, "--today", "2026-12-16", "--ics", out)
        s = out.read_text()
        self.assertEqual(s.count("BEGIN:VEVENT"), s.count("END:VEVENT"))
        self.assertIn("RRULE:FREQ=DAILY", s)
        self.assertIn("SUMMARY:Refill Metformin", s)
        self.assertIn("SUMMARY:Doctor: Dr. Patel at Main St Clinic", s)
        self.assertIn(b"\r\n", out.read_bytes())
        self.assertNotIn("Tylenol", s)



class TripsReadingsWeek(unittest.TestCase):
    MEDS = [{"id": "a", "name": "A", "times": ["morning", "evening"], "supply": {"onHand": 40, "countedOn": "2026-12-16"}},
            {"id": "w", "name": "W", "times": ["morning"], "every": "weekly", "weekday": "Mon"},
            {"id": "p", "name": "P", "asNeeded": True}]

    def go(self, *args, **data):
        return run(write({"meds": self.MEDS, **data}), "--today", "2026-12-16", *args)

    def test_pack(self):
        r = json.loads(self.go("--pack", "14", "--leave", "2026-12-21"))["meds"]
        self.assertEqual((r[0]["need"], r[0]["have"], r[0]["short"]), (34, 30, 4))  # 17 days x 2; 5 days used first
        self.assertEqual((r[1]["need"], r[1]["short"]), (3, None))
        self.assertIsNone(r[2]["need"])
        self.assertIn("get 4 more before Mon Dec 21", self.go("--pack", "14", "--leave", "2026-12-21", "--md"))

    def test_readings_are_not_judged(self):
        rows = [{"date": "2026-12-10", "kind": "Blood pressure", "value": "130/80"}, {"date": "2026-12-12", "kind": "blood pressure", "value": "140/90"},
                {"date": "2026-10-01", "kind": "blood pressure", "value": "200/120"}]
        k = json.loads(self.go("--readings", readings=rows))["kinds"][0]
        self.assertEqual((k["count"], k["average"], k["highest"]), (2, "135/85", "140/90"))
        md = self.go("--readings", "--md", readings=rows).lower()
        for word in ("normal", "danger", "too high", "good"):
            self.assertNotIn(word, md)

    def test_week(self):
        taken = {"2026-12-14": {"a@08:00": "8:05", "w@08:00": "8:05"}, "2026-12-15": {"a@08:00": "x", "a@18:00": "x"}}
        r = json.loads(self.go("--week", taken=taken))
        self.assertEqual([(m["id"], m["ticked"], m["due"]) for m in r["meds"]], [("a", 3, 4), ("w", 1, 1)])
        self.assertEqual(r["meds"][0]["notTicked"], ["Mon Dec 14, 6 PM"])
        self.assertEqual(len(r["daysNotUsed"]), 5)
        self.assertIn("Do not take extra", self.go("--week", "--md", taken=taken))


if __name__ == "__main__":
    unittest.main()
