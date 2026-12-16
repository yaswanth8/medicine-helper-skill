# Reminders

Two kinds, and most people want both:

1. **Medicine alarms on the phone**: the calendar file. `python3 scripts/meds.py data.json --ics medicines.ics` makes one repeating event per time of day ("8 AM: Amlodipine, Metformin, Vitamin D3") with an alarm, plus a refill event and a doctor-visit event (alarm the day before). Open the file on the phone and tap **Add all**. Remake it after any medicine change and delete the old "Medicines" events first, or alarms will double. This works on every plan and doesn't need Claude to be open.
2. **A morning check from Claude** (refills running low, a visit this week, a visit summary still missing): only if the session has a scheduler.

## The job prompt

```
Run my medicine check: use the medicine-helper skill on my Medicine Helper
dashboard (<dashboard URL>). Tell me in plain words about any medicine that is
running low and who to call, any doctor visit in the next 2 days with its
questions, and any visit that still needs a summary. This is an unattended run:
do not change the medicine list; only remind me.
```

## Pick a scheduler

Use the first one this session has. Look for the tools with ToolSearch before deciding one is missing.

| Environment | Tool |
|---|---|
| Claude Code on the web / cloud sessions | `create_trigger` (claude-code-remote) |
| Claude Code CLI or desktop | `CronCreate`, or the app's scheduled tasks |
| Claude.ai / Cowork | the scheduled-task tool or the Schedule button |
| None of these | the calendar file only; suggest saying "check my medicines" on Mondays |

Daily at `7 9 * * *` (9:07 AM local) is enough; medicine alarms come from the calendar. Tell them the time in their own time zone. Reuse an existing medicine-check job instead of adding a second.
