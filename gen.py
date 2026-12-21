"""Generate Nepali (Bikram Sambat) calendar feeds: daily date + tithi, and holidays.

Tithi = moon-sun elongation / 12 deg, taken at sunrise in Kathmandu (Nepal practice).
Lunar months are amanta (new moon to new moon), named by the sidereal sign the Sun
is in at the opening new moon (Lahiri ayanamsa); a month with no sankranti is adhik.
"""
import datetime as dt
import json
import math
import sys

import astronomy as A
import nepali_datetime as nd

NPT = dt.timezone(dt.timedelta(hours=5, minutes=45))
KTM = A.Observer(27.7172, 85.3240, 1400)

BS_MONTHS_NE = ["बैशाख", "जेठ", "असार", "साउन", "भदौ", "असोज", "कात्तिक", "मंसिर", "पुस", "माघ", "फागुन", "चैत"]
BS_MONTHS_EN = ["Baisakh", "Jestha", "Asar", "Shrawan", "Bhadra", "Ashwin", "Kartik", "Mangsir", "Poush", "Magh", "Falgun", "Chaitra"]
# Lunar month names, index 0 = Chaitra
LUNAR_EN = ["Chaitra", "Baisakh", "Jestha", "Asar", "Shrawan", "Bhadra", "Ashwin", "Kartik", "Mangsir", "Poush", "Magh", "Falgun"]
LUNAR_NE = ["चैत्र", "वैशाख", "ज्येष्ठ", "आषाढ", "श्रावण", "भाद्र", "आश्विन", "कार्तिक", "मार्गशीर्ष", "पौष", "माघ", "फाल्गुन"]
TITHI_NE = ["प्रतिपदा", "द्वितीया", "तृतीया", "चतुर्थी", "पञ्चमी", "षष्ठी", "सप्तमी", "अष्टमी", "नवमी", "दशमी",
            "एकादशी", "द्वादशी", "त्रयोदशी", "चतुर्दशी", "पूर्णिमा"]
TITHI_EN = ["Pratipada", "Dwitiya", "Tritiya", "Chaturthi", "Panchami", "Shashthi", "Saptami", "Ashtami", "Navami",
            "Dashami", "Ekadashi", "Dwadashi", "Trayodashi", "Chaturdashi", "Purnima"]
NE_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")


def ne_num(n):
    return str(n).translate(NE_DIGITS)


def tithi_name(t, lang):
    """t in 1..30. Returns (paksha, name)."""
    if lang == "ne":
        if t == 30:
            return "कृष्ण", "औंसी"
        return ("शुक्ल", TITHI_NE[t - 1]) if t <= 15 else ("कृष्ण", TITHI_NE[t - 16])
    if t == 30:
        return "Krishna", "Aunsi"
    return ("Shukla", TITHI_EN[t - 1]) if t <= 15 else ("Krishna", TITHI_EN[t - 16])


def to_time(d: dt.datetime) -> A.Time:
    u = d.astimezone(dt.timezone.utc)
    return A.Time.Make(u.year, u.month, u.day, u.hour, u.minute, u.second + u.microsecond / 1e6)


def to_npt(t: A.Time) -> dt.datetime:
    return t.Utc().replace(tzinfo=dt.timezone.utc).astimezone(NPT)


def local_midnight(d: dt.date) -> dt.datetime:
    return dt.datetime(d.year, d.month, d.day, tzinfo=NPT)


def sunrise(d: dt.date) -> A.Time:
    return A.SearchRiseSet(A.Body.Sun, KTM, A.Direction.Rise, to_time(local_midnight(d)), 1)


def sunset(d: dt.date) -> A.Time:
    return A.SearchRiseSet(A.Body.Sun, KTM, A.Direction.Set, to_time(local_midnight(d)), 1)


def tithi_at(t: A.Time) -> int:
    return int(A.MoonPhase(t) // 12) + 1


def tithi_end(t: A.Time) -> A.Time:
    target = (tithi_at(t) * 12) % 360
    return A.SearchMoonPhase(target, t, 3)


def sidereal_sun(t: A.Time) -> float:
    years = (t.ut - 0) / 365.25  # years since J2000
    ayanamsa = 23.853 + 0.0139694 * years  # Lahiri, linear is fine for decades
    return (A.SunPosition(t).elon - ayanamsa) % 360


class LunarCalendar:
    def __init__(self, start: dt.date, end: dt.date):
        t = to_time(local_midnight(start - dt.timedelta(days=40)))
        stop = to_time(local_midnight(end + dt.timedelta(days=40)))
        self.new_moons = []
        while t.ut < stop.ut:
            nm = A.SearchMoonPhase(0, t, 35)
            self.new_moons.append(nm)
            t = nm.AddDays(5)
        rashi = [int(sidereal_sun(nm) // 30) for nm in self.new_moons]
        # month i spans new_moons[i] .. new_moons[i+1]
        self.months = []
        for i in range(len(self.new_moons) - 1):
            idx = (rashi[i] + 1) % 12
            adhik = rashi[i] == rashi[i + 1]
            self.months.append((self.new_moons[i], self.new_moons[i + 1], idx, adhik))

    def month_at(self, t: A.Time):
        for m in self.months:
            if m[0].ut <= t.ut < m[1].ut:
                return m
        raise ValueError("out of range")

    def tithi_span(self, month_idx: int, tithi: int, near: dt.date):
        """Start/end of `tithi` in the nija lunar month `month_idx` closest to `near`."""
        best = None
        for start, end, idx, adhik in self.months:
            if idx != month_idx or adhik:
                continue
            mid = to_npt(start).date()
            if best is None or abs((mid - near).days) < abs((to_npt(best).date() - near).days):
                best = start
        s = best if tithi == 1 else A.SearchMoonPhase((tithi - 1) * 12, best, 32)
        e = A.SearchMoonPhase((tithi * 12) % 360, s, 3)
        return s, e

    def observe(self, month_idx, tithi, near, when="sunrise"):
        """The civil date a tithi is observed. when: sunrise | sunset | midnight."""
        s, e = self.tithi_span(month_idx, tithi, near)
        d0 = to_npt(s).date() - dt.timedelta(days=1)
        hits = []
        for k in range(4):
            d = d0 + dt.timedelta(days=k)
            if when == "sunrise":
                t = sunrise(d)
            elif when.startswith("sunset"):
                t = sunset(d)
            else:  # nishita, approximated as local midnight at the end of day d
                t = to_time(local_midnight(d + dt.timedelta(days=1)))
            if s.ut <= t.ut < e.ut:
                hits.append(d)
        if hits:
            # sunset_last: tithi at both evenings -> the later one (Laxmi Puja practice)
            return hits[-1] if when == "sunset_last" else hits[0]
        # kshaya at that moment: fall back to the day the tithi is current during daylight
        return to_npt(s).date() if when != "midnight" else to_npt(s).date()


# ---------------------------------------------------------------------------
# Holidays
# ---------------------------------------------------------------------------

# Official 2083 list (Nepal Gazette Part 5, Vol 75, No 67, 18 Falgun 2082). (BS month, day, name, scope)
OFFICIAL_2083 = [
    (1, 1, "Nepali New Year", None),
    (1, 18, "Buddha Jayanti / Ubhauli", None),
    (1, 18, "International Workers' Day", None),
    (2, 15, "Republic Day", None),
    (5, 12, "Janai Purnima / Raksha Bandhan", None),
    (5, 13, "Gai Jatra", "Kathmandu Valley & Newar community"),
    (5, 19, "Shree Krishna Janmashtami", None),
    (5, 19, "Gaura Parva", "observing communities"),
    (5, 29, "Haritalika Teej", "women"),
    (6, 3, "Constitution Day", None),
    (6, 9, "Indra Jatra", "Kathmandu Valley"),
    (6, 18, "Jitiya Parva", "women who observe it"),
    (6, 25, "Ghatasthapana", None),
    (6, 31, "Dashain: Fulpati", None),
    (7, 1, "Dashain holiday", None),
    (7, 2, "Dashain: Maha Ashtami", None),
    (7, 3, "Dashain: Maha Navami", None),
    (7, 4, "Dashain: Vijaya Dashami (Tika)", None),
    (7, 5, "Dashain: Ekadashi", None),
    (7, 6, "Dashain: Dwadashi", None),
    (7, 22, "Tihar: Laxmi Puja", None),
    (7, 23, "Tihar holiday", None),
    (7, 24, "Tihar: Govardhan Puja / Mha Puja", None),
    (7, 25, "Tihar: Bhai Tika", None),
    (7, 25, "Falgunanda Jayanti", "Kirat followers"),
    (7, 26, "Tihar holiday", None),
    (7, 29, "Chhath Parva", None),
    (8, 17, "International Day of Persons with Disabilities", "employees with disabilities"),
    (9, 9, "Dhanya Purnima / Udhauli / Yomari Punhi", None),
    (9, 10, "Christmas Day", None),
    (9, 15, "Tamu Lhosar", None),
    (9, 15, "Dura Mhaipru Nakuma", "Dura community"),
    (9, 27, "Prithvi Jayanti / National Unity Day", None),
    (10, 1, "Maghe Sankranti / Maghi", None),
    (10, 16, "Martyrs' Day", None),
    (10, 24, "Sonam Lhosar", None),
    (10, 28, "Basanta Panchami", "educational institutions"),
    (11, 7, "National Democracy Day", None),
    (11, 22, "Maha Shivaratri", None),
    (11, 24, "International Women's Day", None),
    (11, 25, "Gyalpo Lhosar", None),
    (12, 7, "Fagu Purnima (Holi), hills", "hill & mountain districts"),
    (12, 8, "Fagu Purnima (Holi), Terai", "Terai districts"),
    (12, 23, "Ghode Jatra", "Kathmandu Valley"),
]

# Fixed solar (BS) dates, used for years without an official list.
FIXED_BS = [
    (1, 1, "Nepali New Year", None),
    (2, 15, "Republic Day", None),
    (4, 1, "Shrawan Sankranti", "observance"),
    (6, 3, "Constitution Day", None),
    (9, 15, "Tamu Lhosar", None),
    (9, 27, "Prithvi Jayanti / National Unity Day", None),
    (10, 1, "Maghe Sankranti / Maghi", None),
    (10, 16, "Martyrs' Day", None),
    (11, 7, "National Democracy Day", None),
]
FIXED_AD = [
    (5, 1, "International Workers' Day", None),
    (12, 3, "International Day of Persons with Disabilities", "employees with disabilities"),
    (12, 25, "Christmas Day", None),
    (3, 8, "International Women's Day", None),
]

# Lunar rules: (amanta month index [0=Chaitra], tithi 1..30, name, scope, observed-at)
# Krishna-paksha tithis are 16..30 of the amanta month (Nepal names them by the next month).
LUNAR_RULES = [
    (0, 8, "Chaite Dashain", "observance", "sunrise"),
    (0, 9, "Ram Navami", "observance", "sunrise"),
    (0, 30, "Mata Tirtha Aunsi (Mother's Day)", "observance", "sunrise"),
    (1, 15, "Buddha Jayanti / Ubhauli", None, "sunrise"),
    (3, 15, "Guru Purnima", "observance", "sunrise"),
    (3, 29, "Ghanta Karna", "observance", "sunrise"),
    (4, 5, "Naag Panchami", "observance", "sunrise"),
    (4, 15, "Janai Purnima / Raksha Bandhan", None, "sunrise"),
    (4, 16, "Gai Jatra", "Kathmandu Valley & Newar community", "sunrise"),
    (4, 23, "Shree Krishna Janmashtami", None, "midnight"),
    (4, 30, "Kushe Aunsi (Father's Day)", "observance", "sunrise"),
    (5, 3, "Haritalika Teej", "women", "sunrise"),
    (5, 5, "Rishi Panchami", "observance", "sunrise"),
    (5, 14, "Indra Jatra", "Kathmandu Valley", "sunrise"),
    (5, 23, "Jitiya Parva", "women who observe it", "sunrise"),
    (6, 1, "Ghatasthapana", None, "sunrise"),
    (6, 7, "Dashain: Fulpati", None, "sunrise"),
    (6, 8, "Dashain: Maha Ashtami", None, "sunrise"),
    (6, 9, "Dashain: Maha Navami", None, "sunrise"),
    (6, 10, "Dashain: Vijaya Dashami (Tika)", None, "sunrise"),
    (6, 11, "Dashain: Ekadashi", None, "sunrise"),
    (6, 15, "Kojagrat Purnima", "observance", "sunrise"),
    (6, 28, "Tihar: Kag Tihar", "observance", "sunrise"),
    (6, 29, "Tihar: Kukur Tihar", "observance", "sunrise"),
    (6, 30, "Tihar: Laxmi Puja", None, "sunset_last"),
    (7, 1, "Tihar: Govardhan Puja / Mha Puja", None, "sunrise"),
    (7, 2, "Tihar: Bhai Tika", None, "sunrise"),
    (7, 6, "Chhath Parva", None, "sunset"),
    (8, 15, "Dhanya Purnima / Udhauli / Yomari Punhi", None, "sunrise"),
    (10, 1, "Sonam Lhosar", None, "sunrise"),
    (10, 5, "Basanta Panchami", "educational institutions", "sunrise"),
    (10, 29, "Maha Shivaratri", None, "midnight"),
    (11, 1, "Gyalpo Lhosar", None, "sunrise"),
    (11, 15, "Fagu Purnima (Holi), hills", "hill & mountain districts", "midnight"),
    (11, 30, "Ghode Jatra", "Kathmandu Valley", "sunrise"),
]
# Observances shown on official years too (not on the government list)
OBSERVANCE_ONLY = {r[2] for r in LUNAR_RULES if r[3] == "observance"} | {"Shrawan Sankranti"}


def bs_to_ad(y, m, d) -> dt.date:
    return nd.date(y, m, d).to_datetime_date()


def lunar_month_near(bs_year, lunar_idx):
    """A rough AD date inside the given lunar month of the given BS year."""
    # Lunar month idx k (1=Baisakh..11=Falgun, 0=Chaitra) overlaps solar BS month k (Chaitra -> 12)
    solar = 12 if lunar_idx == 0 else lunar_idx
    return bs_to_ad(bs_year, solar, 1)


def holidays_for(bs_year, lunar: LunarCalendar):
    """Returns list of (date, name, scope, provisional)."""
    out = []
    if bs_year == 2083:
        for m, d, name, scope in OFFICIAL_2083:
            out.append((bs_to_ad(bs_year, m, d), name, scope, False))
        for idx, t, name, scope, when in LUNAR_RULES:
            if name in OBSERVANCE_ONLY:
                out.append((lunar.observe(idx, t, lunar_month_near(bs_year, idx), when), name, scope, False))
        out.append((bs_to_ad(bs_year, 4, 1), "Shrawan Sankranti", "observance", False))
        return out
    start, end = bs_to_ad(bs_year, 1, 1), bs_to_ad(bs_year + 1, 1, 1)
    for m, d, name, scope in FIXED_BS:
        out.append((bs_to_ad(bs_year, m, d), name, scope, False))
    for m, d, name, scope in FIXED_AD:
        for y in (start.year, end.year):
            day = dt.date(y, m, d)
            if start <= day < end:
                out.append((day, name, scope, False))
    for idx, t, name, scope, when in LUNAR_RULES:
        day = lunar.observe(idx, t, lunar_month_near(bs_year, idx), when)
        if start <= day < end:
            out.append((day, name, scope, scope != "observance"))
            if name == "Fagu Purnima (Holi), hills":
                out.append((day + dt.timedelta(days=1), "Fagu Purnima (Holi), Terai", "Terai districts", True))
    return out


def lunar_rule_check(lunar: LunarCalendar):
    """Compare computed lunar dates against the official 2083 list."""
    official = {}
    for m, d, name, scope in OFFICIAL_2083:
        official.setdefault(name, bs_to_ad(2083, m, d))
    rows = []
    for idx, t, name, scope, when in LUNAR_RULES:
        if name in official:
            got = lunar.observe(idx, t, lunar_month_near(2083, idx), when)
            rows.append((name, official[name], got, "ok" if got == official[name] else "DIFF"))
    return rows


# ---------------------------------------------------------------------------
# ICS
# ---------------------------------------------------------------------------

def esc(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def fold(line):
    """Fold to 75 octets without splitting a UTF-8 sequence."""
    out, cur, limit = [], b"", 75
    for ch in line:
        b = ch.encode()
        if len(cur) + len(b) > limit:
            out.append(cur)
            cur, limit = b" ", 75
        cur += b
    out.append(cur)
    return b"\r\n".join(out).decode()


def calendar(name, desc, color, events):
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//nepali-patro-ics//EN", "CALSCALE:GREGORIAN",
        "METHOD:PUBLISH", f"X-WR-CALNAME:{esc(name)}", f"X-WR-CALDESC:{esc(desc)}",
        "X-WR-TIMEZONE:Asia/Kathmandu", f"X-APPLE-CALENDAR-COLOR:{color}",
        "REFRESH-INTERVAL;VALUE=DURATION:P7D", "X-PUBLISHED-TTL:P7D",
    ]
    for uid, day, summary, description in events:
        lines += [
            "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{stamp}",
            f"DTSTART;VALUE=DATE:{day:%Y%m%d}", f"DTEND;VALUE=DATE:{day + dt.timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{esc(summary)}", f"DESCRIPTION:{esc(description)}", "TRANSP:TRANSPARENT", "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(fold(l) for l in lines) + "\r\n"


SHORT = {"International Workers' Day": "Labour Day", "International Women's Day": "Women's Day",
         "International Day of Persons with Disabilities": "Disability Day", "Shree Krishna Janmashtami": "Janmashtami",
         "Prithvi Jayanti / National Unity Day": "Prithvi Jayanti", "Fagu Purnima (Holi), hills": "Holi (hills)",
         "Fagu Purnima (Holi), Terai": "Holi (Terai)", "Dhanya Purnima / Udhauli / Yomari Punhi": "Yomari Punhi",
         "National Democracy Day": "Democracy Day"}


def short_name(name):
    if name in SHORT:
        return SHORT[name]
    for p in ("Dashain: ", "Tihar: "):
        name = name.removeprefix(p)
    return name.split(" (")[0].split(" / ")[0]


def widget_data(start, wdays, hol):
    """Compact feed for the iPhone widget: 1 char per day for tithi and lunar month."""
    bs, prev = [], None
    for b, *_ in wdays:
        if (b.year, b.month) != prev:
            bs.append([b.year, b.month, b.day, 0])
            prev = (b.year, b.month)
        bs[-1][3] += 1
    return {
        "v": 1, "start": start.isoformat(), "bs": bs,
        "tithi": "".join(chr(64 + t) for _, t, _, _ in wdays),           # A=1 .. ^=30
        "lunar": "".join((chr(65 + i) if a else chr(97 + i)) for _, _, i, a in wdays),  # a=Chaitra; capital = adhik
        "holidays": [[d.isoformat(), short_name(n), 0 if s == "observance" else 1]
                     for d, n, s, _ in hol if not n.endswith(" holiday") and n != "Shrawan Sankranti"],
    }


def main(first_bs=2083, last_bs=2085, outdir="."):
    start, end = bs_to_ad(first_bs, 1, 1), bs_to_ad(last_bs + 1, 1, 1)
    lunar = LunarCalendar(start, end)

    daily_ne, daily_en, wdays = [], [], []
    d = start
    while d < end:
        bs = nd.date.from_datetime_date(d)
        sr = sunrise(d)
        t = tithi_at(sr)
        ends = to_npt(tithi_end(sr))
        _, _, midx, adhik = lunar.month_at(sr)
        pak_ne, tn_ne = tithi_name(t, "ne")
        pak_en, tn_en = tithi_name(t, "en")
        # Nepal names the month of a Krishna-paksha tithi by the following (purnimanta) month
        pidx = (midx + 1) % 12 if t > 15 and not adhik else midx
        lm_ne = ("अधिक " if adhik else "") + LUNAR_NE[pidx]
        lm_en = ("Adhik " if adhik else "") + LUNAR_EN[pidx]
        end_txt = f"{ends:%a %d %b %H:%M}"
        if (ends - to_npt(sr)).total_seconds() < 45 * 60:
            end_txt += " (close to sunrise: Nepal's official panchang may show the next tithi)"
        uid = f"bs-{bs.year}-{bs.month:02d}-{bs.day:02d}@nepali-patro"
        daily_ne.append((uid, d, f"{BS_MONTHS_NE[bs.month-1]} {ne_num(bs.day)} · {tn_ne}",
                         f"वि.सं. {ne_num(bs.year)} {BS_MONTHS_NE[bs.month-1]} {ne_num(bs.day)}\n"
                         f"{lm_ne} {pak_ne} {tn_ne}\n"
                         f"BS {bs.year} {BS_MONTHS_EN[bs.month-1]} {bs.day} · {lm_en} {pak_en} {tn_en}\n"
                         f"Tithi at Kathmandu sunrise ({to_npt(sr):%H:%M}); ends {end_txt} NPT"))
        daily_en.append((uid, d, f"{BS_MONTHS_EN[bs.month-1]} {bs.day} · {tn_en}",
                         f"BS {bs.year} {BS_MONTHS_EN[bs.month-1]} {bs.day}\n{lm_en} {pak_en} {tn_en}\n"
                         f"Tithi at Kathmandu sunrise ({to_npt(sr):%H:%M}); ends {end_txt} NPT"))
        wdays.append((bs, t, pidx, adhik))
        d += dt.timedelta(days=1)

    hol = []
    for y in range(first_bs, last_bs + 1):
        hol += holidays_for(y, lunar)
    hol.sort(key=lambda h: (h[0], h[1]))
    hol_events = []
    for day, name, scope, prov in hol:
        bs = nd.date.from_datetime_date(day)
        title = name + (f" ({scope})" if scope and scope != "observance" else "")
        if prov:
            title += " *"
        kind = "Festival / observance (not a public holiday)" if scope == "observance" else "Public holiday"
        note = (f"{kind}\nBS {bs.year} {BS_MONTHS_EN[bs.month-1]} {bs.day}\n"
                + ("Source: Government of Nepal notice for 2083" if bs.year == 2083 and scope != "observance"
                   else "Computed from the lunar calendar; the government notice for this year may differ."
                   if prov else "Fixed date" if scope != "observance" else "Computed from the lunar calendar"))
        slug = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")
        hol_events.append((f"{day:%Y%m%d}-{slug}@nepali-patro", day, title, note))

    files = {
        "nepali-patro.ics": calendar("नेपाली पात्रो", "Bikram Sambat date and tithi (Kathmandu sunrise)", "#C8102E", daily_ne),
        "nepali-patro-en.ics": calendar("Nepali Calendar", "Bikram Sambat date and tithi (Kathmandu sunrise)", "#C8102E", daily_en),
        "nepal-holidays.ics": calendar("Nepal Holidays", "Public holidays and festivals of Nepal. * = provisional (computed)", "#003893", hol_events),
    }
    with open(f"{outdir}/widget-data.json", "w", encoding="utf-8") as f:
        json.dump(widget_data(start, wdays, hol), f, ensure_ascii=False, separators=(",", ":"))
    for fn, body in files.items():
        with open(f"{outdir}/{fn}", "w", encoding="utf-8", newline="") as f:
            f.write(body)
        print(fn, body.count("BEGIN:VEVENT"), "events")
    return lunar


if __name__ == "__main__":
    if sys.argv[1:] == ["check"]:
        lunar = LunarCalendar(dt.date(2026, 4, 1), dt.date(2027, 5, 1))
        for m in lunar.months:
            print(f"{to_npt(m[0]):%Y-%m-%d} {LUNAR_EN[m[2]]}{' ADHIK' if m[3] else ''}")
        for row in lunar_rule_check(lunar):
            print(*row)
    else:
        main(outdir=sys.argv[1] if len(sys.argv) > 1 else ".")
