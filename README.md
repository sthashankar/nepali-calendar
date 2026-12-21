# Nepali Calendar (नेपाली पात्रो) for Apple Calendar

Calendar subscriptions for the Bikram Sambat (BS) date, tithi and Nepal's holidays. Subscribe once and updates arrive automatically (the feeds ask calendars to refresh weekly).

Page with subscribe buttons: https://sthashankar.github.io/nepali-calendar/

| Calendar | Shows | Subscribe |
|---|---|---|
| नेपाली पात्रो | Nepali date and tithi every day, in Nepali script: "पुस ६ · द्वादशी" | `webcal://sthashankar.github.io/nepali-calendar/nepali-patro.ics` |
| Nepali Calendar (English) | The same in English letters: "Poush 6 · Dwadashi" | `webcal://sthashankar.github.io/nepali-calendar/nepali-patro-en.ics` |
| Nepal Holidays | Public holidays and festivals | `webcal://sthashankar.github.io/nepali-calendar/nepal-holidays.ics` |

**iPhone:** tap a `webcal://` link, or Settings → Calendar → Accounts → Add Account → Other → Add Subscribed Calendar, and paste the link.
**Mac:** Calendar → File → New Calendar Subscription, and paste the link.
**Google Calendar:** Other calendars → + → From URL, and paste the link with `https://` instead of `webcal://`.

## What's in it

- Covers BS 2083–2085 (April 2026 – April 2029).
- **Tithi** is the tithi at sunrise in Kathmandu, as in Nepali panchang. Each day's notes give the lunar month, paksha and when the tithi ends. When the tithi changes within 45 minutes of sunrise the notes say so, because the official panchang may then show the next tithi.
- **Holidays for 2083** are the Government of Nepal list (Nepal Gazette, 18 Falgun 2082). Later years are calculated from the lunar calendar and marked `*` until the government publishes its list.
- Eid ul-Fitr and Eid ul-Adha are not included: their dates depend on moon sighting.

## Updating

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python gen.py .
```

Then commit and push the `.ics` files. To add a year's official holiday list, add it to `gen.py` next to `OFFICIAL_2083` and use it in `holidays_for`.

`.venv/bin/python gen.py check` compares the calculated festival dates with the official 2083 list.

## How it works

- BS dates come from the [`nepali-datetime`](https://pypi.org/project/nepali-datetime/) month tables.
- Sun and moon positions come from [`astronomy-engine`](https://pypi.org/project/astronomy-engine/). Tithi is the moon-sun elongation divided by 12°.
- Lunar months run new moon to new moon and are named by the sidereal sign of the Sun (Lahiri). A month without a sankranti is adhik and has no festivals. Krishna-paksha days take the next month's name, as in Nepal.
