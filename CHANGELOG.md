# Changelog

## 1.2.0 (2026-12-31)
- **One call for refills**: `--one-call` gathers everything due in two weeks into one pharmacy call and one doctor call, with what to say.
- **What changed**: `--changes` makes a page of new, stopped and changed medicines for the next doctor.
- **Fixed**: **a weekly medicine saved without its day was shown, and given an alarm, every day.** It is now listed under "NOT SURE, check the label before taking" until the day is known, in the list, the alarms and the dashboard. Times like "before breakfast" are understood instead of dropped, "every other day" works, and Vitamin D and B12 are no longer called the same medicine. **Already using the dashboard? Ask Claude to put the new page over it once; your list stays.**
- Shorter instructions; 7 back-test cases in `tests/test_backtest.py`, 1 new eval.

## 1.1.0 (2026-12-24)
- **Packing for a trip**: `meds.py --pack 14 --leave DATE` counts the pills to bring with spare days, and says what to refill before leaving.
- **Home readings**: save blood pressure or sugar readings and show the doctor one clear page. It never says whether a number is good or bad.
- **Your week**: `--week` shows which pills were ticked and which were not, without blame.
- 3 new tests, 1 new eval.

## 1.0.0 (2026-12-16)
- `/medicine-helper` for older adults and the family who help them: send photos of the bottles or type the medicines, and it keeps one simple list (name, strength, how much, when, what for, who prescribed).
- **Today's pills** by morning, midday, evening and bedtime, with big **Taken** buttons on the dashboard.
- **Refills**: counts down pills from the label's fill date and quantity, says who to call and the phone number a week before the last pill, two weeks when no refills are left (the doctor must approve), and suggests asking at an upcoming visit.
- **Doctor visits**: a short question list before (most important first, plus "what is this medicine for?" and prescriptions to renew), and a plain summary after (what the doctor said, medicine changes, to do, next visit, still not clear), with medical words translated.
- **Printable one-page medicine list** (`meds.py --sheet`, or Print on the dashboard) with allergies, conditions, contacts and visit questions.
- **Phone alarms**: `meds.py --ics` makes a calendar file with one alarm per time of day, refill reminders and visit reminders.
- Safety first: emergency signs mean 911, never changes or judges a medicine or dose, points to the pharmacist and doctor, suggests calling family. Replies in the user's language; caregiver mode for a son or daughter setting it up.
- 13 tests, 5 evals, once-per-chat update check.
