"""Back-test: everyday cases the 1.1.0 release got wrong, plus the commands added in 1.2.0."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(os.environ.get("SKILL_ROOT") or Path(__file__).resolve().parent.parent)
SCRIPTS = ROOT / "medicine-helper" / "scripts"


def run(script, *args, stdin=None, **files):
    """Run a script in a fresh folder holding `files` (name__ext=content); return its text."""
    with tempfile.TemporaryDirectory() as d:
        for name, content in files.items():
            text = content if isinstance(content, str) else json.dumps(content)
            (Path(d) / name.replace("__", ".")).write_text(text)
        r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], cwd=d, input=stdin,
                           capture_output=True, text=True)
        out = r.stdout + "".join(p.read_text() for p in Path(d).glob("*.ics"))
        return out if r.returncode in (0, 1) and out else out + r.stderr


def data(*args, **kw):
    return json.loads(run(*args, **kw))


TODAY = ("--today", "2026-12-28")  # a Monday


def med(i, name, times=("morning",), **kw):
    return {"id": i, "name": name, "dose": "1 tablet", "times": list(times), "purpose": "x", **kw}


def box(*meds):
    return {"profile": {"name": "Lakshmi", "pharmacy": {"name": "CVS", "phone": "555-0100"}, "doctors": [{"name": "Dr. Patel", "phone": "555-0199"}]}, "meds": list(meds)}


class Safety(unittest.TestCase):
    """A weekly medicine taken daily can kill (methotrexate), so an unclear day is never shown as today's pill."""
    MEDS = box(med("mtx", "Methotrexate", every="weekly"), med("al", "Alendronate", every="twice a week"), med("aml", "Amlodipine"))

    def test_unclear_days_are_asked_about_not_shown_as_todays_pill(self):
        out = run("meds.py", "d.json", *TODAY, "--md", d__json=self.MEDS)
        todays, unsure = out.split("NOT SURE")
        self.assertIn("Amlodipine", todays)
        for name in ("Methotrexate", "Alendronate"):
            self.assertNotIn(name, todays.split("MORNING")[1])
            self.assertIn(name, unsure)

    def test_no_daily_alarm_for_them(self):
        out = run("meds.py", "d.json", "--ics", "a.ics", *TODAY, d__json=self.MEDS)
        alarms = [x for x in out.splitlines() if x.startswith("SUMMARY:Medicines")]
        self.assertTrue(alarms)
        self.assertNotIn("Methotrexate", " ".join(alarms))

    def test_a_known_weekday_shows_only_that_day(self):
        d = box(med("mtx", "Methotrexate", every="weekly", weekday="Mon"))
        self.assertIn("[ ] Methotrexate", run("meds.py", "d.json", *TODAY, "--md", d__json=d))
        self.assertNotIn("[ ] Methotrexate", run("meds.py", "d.json", "--today", "2026-12-29", "--md", d__json=d))

    def test_before_breakfast_is_not_lost(self):
        self.assertIn("[ ] Levothyroxine", run("meds.py", "d.json", *TODAY, "--md", d__json=box(med("lev", "Levothyroxine", ["before breakfast"]))))

    def test_vitamin_d_and_b12_are_not_the_same_medicine(self):
        out = run("meds.py", "d.json", *TODAY, "--md", d__json=box(med("vd", "Vitamin D"), med("vb", "Vitamin B12")))
        self.assertNotRegex(out, r"(?i)twice|same medicine")


class Features(unittest.TestCase):
    MEDS = box(med("met", "Metformin", ("morning", "evening"), supply={"onHand": 10, "countedOn": "2026-12-28"}, refillsLeft=2, startedOn="2026-11-20"),
               med("aml", "Amlodipine", supply={"onHand": 12, "countedOn": "2026-12-28"}, refillsLeft=0,
                   changes=[{"date": "2026-12-01", "from": "2.5 mg", "to": "5 mg"}]))

    def test_one_call_sends_each_refill_to_the_right_place(self):
        out = run("meds.py", "d.json", "--one-call", *TODAY, "--md", d__json=self.MEDS)
        pharmacy, doctor = out.split("555-0199")
        self.assertIn("Metformin", pharmacy)
        self.assertIn("Amlodipine", doctor)

    def test_changes_page(self):
        out = run("meds.py", "d.json", "--changes", *TODAY, "--md", d__json=self.MEDS)
        self.assertRegex(out, r"NEW: Metformin")
        self.assertRegex(out, r"CHANGED: Amlodipine.*2.5 mg to 5 mg")


if __name__ == "__main__":
    unittest.main()
