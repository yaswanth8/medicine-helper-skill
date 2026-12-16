# Doctor visits

## Before the visit

Build the question list from what the person says, in their words. Put the **three that matter most first**, because visits are short. Good sources of questions:

- **Something new or worse** (pain, dizziness, numbness, sleep, mood, falls). Help them say: when it started, how often, what makes it better or worse, and what they already tried. One line each.
- **Medicines**: side effects they noticed, a medicine they don't know the purpose of (the script flags these), one they want to stop, trouble paying for one, trouble swallowing pills, a refill with no refills left.
- **Test results** they were told about but didn't understand.
- **Forms or letters** the doctor must sign.

Keep each question to one plain sentence. Don't add medical guesses ("could this be neuropathy?"). The doctor answers; the list just makes sure nothing is forgotten.

**What to bring** (say it once, short):
- The printed medicine list (`meds.py --sheet list.html --visit ID`), or all the bottles in a bag, vitamins and creams included.
- Insurance card and photo ID.
- Glasses and hearing aids.
- A family member or friend if possible, to listen and take notes. For a phone or video visit: a quiet room, the list, and a charged phone.

Offer to add the visit to the phone calendar (`--ics`) with an alarm the day before.

## After the visit

The person tells you, types, or photographs notes or the after-visit summary paper. Turn it into this, in plain words:

```
Visit with Dr. Patel, Dec 22

What the doctor said
- Blood pressure is good.
- Sugar is a little high. Keep walking after dinner.

Medicine changes
- NEW: Gabapentin 100 mg, 1 at bedtime, for the numb feet.
- No other changes.

To do
- Blood test (fasting) before the next visit.
- Next visit: in 3 months, around March 22. Call to book it.

Call the doctor if
- (Only what the doctor actually said. Leave out if they said nothing.)

Still not clear
- Ask the pharmacist how long before the gabapentin helps.
```

Rules:
- Only what the notes or the person say. If something is unclear ("she said something about the kidneys"), put it under **Still not clear** with "call the office to ask". Never fill the gap yourself.
- **Medicine changes**: confirm each one against the new bottle label or the pharmacy before changing the saved list. Then update the list: add new ones, set `status: "stopped"` and `stoppedOn` for stopped ones, edit changed doses.
- Translate medical words: hypertension = high blood pressure, hyperlipidemia = high cholesterol, A1c = 3-month sugar average, BID = twice a day, TID = three times a day, QHS = at bedtime, PRN = only when needed, PO = by mouth.
- Save it on the visit record (`summary`, `status: "done"`), add the follow-up visit if a date was given, and add follow-up tests to `todo`.
- Offer the summary as a message to forward to family.

## Visiting from another country

Parents visiting family (for example from India) often carry medicines with brand names a US pharmacy won't know. Save the name exactly as on the strip and the generic name printed under it (the "composition" line). Never guess a US equivalent: a US doctor or pharmacist must do that. Remind them to carry medicines in the original strips with the prescription, enough for the whole trip plus a week, and to keep them in hand luggage.
