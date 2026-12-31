# Medicine Helper: a Claude skill for parents and seniors

Version 1.2.0 · [Changelog](CHANGELOG.md) · [Download](https://github.com/yaswanth8/medicine-helper-skill/raw/main/dist/medicine-helper.zip)

A calm, plain-words helper for medicines and doctor visits. Send Claude a photo of each medicine bottle (or type them), and it keeps the list, says what to take now, tells you when to call for a refill, and gets you ready for the doctor. Made for older adults, and for the son or daughter who sets it up for them.

```
/medicine-helper
here are my mom's medicines (photos of the bottles)
what do I take tonight?
I picked up the metformin, 60 tablets
I see Dr. Patel on Tuesday. My feet feel numb at night.
back from the doctor. She said to stop the vitamin D...
print my medicine list
```

## What you get

```
Refill: Metformin has about 4 days left. Call CVS Main St at 555-201-9000 for a refill.
Refill: Amlodipine has about 9 days left. No refills left: ask Dr. Patel for a new
        prescription at the visit on Tue Dec 22, or call the office now.

MORNING
  [ ] Amlodipine 5 mg 1 tablet  (8 AM, for blood pressure)
  [ ] Metformin 500 mg 1 tablet  (8 AM, with food, for diabetes)

BEDTIME
  [ ] Atorvastatin 10 mg 1 tablet  (9 PM, for cholesterol)

Doctor visit: Dr. Patel, Tue Dec 22 at 10:30 AM, in 6 days. 2 questions ready.
```

- **One call for refills**: everything running low in one pharmacy call, with the words to say.
- **What changed since last time**: a page of new, stopped and changed medicines for the next doctor.
- **Going on a trip**: how many pills to pack, and what to refill before you leave.
- **Blood pressure and sugar readings**: say the number, it saves it, and makes one clear page for the doctor.
- **How was my week?** Which pills were ticked and which were not, kindly.
- **What to take now**, grouped by morning, midday, evening and bedtime, with what each one is for.
- **Refill reminders** with who to call and the phone number, a week before the last pill (two weeks when the doctor has to approve a new prescription).
- **Ready for the doctor**: your worries turned into a short question list, most important first, plus what to bring.
- **After the visit**: tell Claude what the doctor said, or send a photo of the visit paper, and get a short summary: what was found, medicine changes, what to do, the next visit, and what is still unclear. Medical words in plain English. Easy to forward to family.
- **A printable one-page medicine list** with allergies, conditions, doctors, pharmacy and a family contact. Take it to every visit and the ER.
- **A big-text dashboard** (on plans with artifacts): today's pills with large **Taken** buttons, refill bars, the next visit with its questions, a Bigger text button and Print.
- **Phone alarms on any plan**: a calendar file with one alarm per time of day, plus refill and visit reminders.
- **Talks your language**: replies in Telugu, Hindi, Spanish or whatever you write in, keeping medicine names as on the label.
- **Safe by design**: emergency signs always mean "call 911 now". It never starts, stops or changes a medicine or dose, never says whether medicines are safe together, and never diagnoses. It points to the pharmacist and doctor, and suggests calling family for big decisions.

Not medical advice. The doctor and pharmacist make every medical decision.

![Dashboard](docs/dashboard.png)

## Install

- **Claude.ai, any plan including Free**:
  1. Download [`dist/medicine-helper.zip`](dist/medicine-helper.zip).
  2. In Settings → Capabilities, turn on **Code execution and file creation** (called **Create and edit files** in newer layouts).
  3. Upload the zip in **Customize → Skills**.
- **Claude Code**: copy the `medicine-helper/` folder into `~/.claude/skills/`.

Setting it up for a parent? Install it on their Claude account, then sit with them for the first list. After that they just talk to Claude.

## Inside

```
medicine-helper/
  SKILL.md                  how Claude uses it
  references/safety.md      emergencies, what it never does, missed doses
  references/visits.md      before and after a doctor visit, plain-English medical words
  references/scheduling.md  phone alarms and daily checks
  scripts/meds.py           today, refills, visits, printable list, calendar file
  scripts/check_update.py   once-per-chat update check
  assets/medicine-helper.html  the dashboard
```

## Develop

```
python3 -m unittest discover -s tests -v   # tests
python3 tools/build.py                      # rebuild dist/
python3 tools/build.py --check              # CI: versions agree and dist/ is current
```

Release: bump `medicine-helper/VERSION`, the Version line in SKILL.md and CHANGELOG.md, rebuild, push.

MIT License.
