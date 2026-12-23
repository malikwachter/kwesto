"""Rhythm of dailies in the style of cron jobs, but only about days.

A rhythm has three fields, separated by spaces:

    DAY   MONTH  WEEKDAY
    1-31  1-12   1-7 (1 = Monday … 7 = Sunday, 0 also works for Sunday)

Allowed in every field (like cron):
    *        every
    5        exactly this one
    1,15     list
    1-5      range
    */2      every second one (starting at the smallest value)
    10-20/3  every third one within the range

Examples:
    * * *          daily
    * * 1-5        Monday to Friday
    * * 1,3,5      Mon, Wed, Fri
    1,15 * *       on the 1st and 15th of every month
    1 */3 *        on the 1st of every third month (Jan, Apr, Jul, Oct)
    24 12 *        every year on December 24

Like cron: if DAY and WEEKDAY are both restricted, it is enough
if one of them matches ("1 * 1" = every 1st of the month AND every Monday).

Cron cannot say "every 3 days": "*/3" starts again on the 1st of every month.
So there is a second kind of rhythm, an interval counted from an anchor day:

    every 3 2026-12-16   due on Dec 16, 19, 22, … (never before the anchor)

The anchor is part of the text, so the rhythm needs no extra column and a backup carries it along.
"""
from datetime import date, timedelta

FIELDS = [("day", 1, 31), ("month", 1, 12), ("weekday", 0, 7)]
EVERY_MIN, EVERY_MAX = 2, 365   # "every 1 day" is simply daily; a year is the longest useful gap


class RhythmError(ValueError):
    """An invalid expression. `key` and `params` let the app show the error in any language."""

    def __init__(self, key, **params):
        super().__init__(key)
        self.key, self.params = key, params


def read_field(text, name, smallest, largest):
    """Turns "1-5,10" into the set {1, 2, 3, 4, 5, 10}."""
    values = set()
    for part in text.split(","):
        span, _, step = part.partition("/")
        step = int(step) if step else 1
        if step < 1:
            raise RhythmError("rhythm.step_min", field=name)
        if span == "*":
            start, end = smallest, largest
        elif "-" in span:
            start, end = (int(x) for x in span.split("-", 1))
        else:
            start = end = int(span)
        if not (smallest <= start <= end <= largest):
            raise RhythmError("rhythm.out_of_range", field=name, part=part, min=smallest, max=largest)
        values.update(range(start, end + 1, step))
    return values


def parse(expression):
    """Checks the expression and returns (days, months, weekdays, day_any, weekday_any)."""
    parts = (expression or "").split()
    if len(parts) != 3:
        raise RhythmError("rhythm.three_fields")
    try:
        sets = [read_field(p, *f) for p, f in zip(parts, FIELDS)]
    except RhythmError:
        raise
    except ValueError:   # int("a") fails: something other than numbers was typed
        raise RhythmError("rhythm.only_numbers") from None
    if 7 in sets[2]:
        sets[2].add(0)   # 7 and 0 are both Sunday
    return (*sets, parts[0] == "*", parts[2] == "*")


def parse_every(expression):
    """"every 3 2026-12-16" → (3, date(2026, 12, 16)). None if it is a cron expression."""
    parts = (expression or "").split()
    if not parts or parts[0] != "every":
        return None
    try:
        if len(parts) != 3:
            raise ValueError
        n, anchor = int(parts[1]), date.fromisoformat(parts[2])
        if anchor.isoformat() != parts[2]:   # fromisoformat also takes "20261216": keep one spelling
            raise ValueError
    except ValueError:
        raise RhythmError("rhythm.every_format") from None
    if not EVERY_MIN <= n <= EVERY_MAX:
        raise RhythmError("rhythm.every_range", min=EVERY_MIN, max=EVERY_MAX)
    return n, anchor


def check(expression):
    """Raises RhythmError if the expression is neither an interval nor a valid cron expression.
    Returns the interval (n, anchor) or None for cron, so the caller need not parse it again."""
    every = parse_every(expression)
    if every is None:
        parse(expression)
    return every


def same_days(a, b):
    """Do two expressions give the same days? Two intervals of the same length whose anchors are
    a whole number of steps apart do (from the later anchor on): the edit form sends the next date
    as anchor, which must not count as a change."""
    ea, eb = parse_every(a), parse_every(b)
    if ea and eb:
        return ea[0] == eb[0] and (ea[1] - eb[1]).days % ea[0] == 0
    return a == b


def matches(expression, day):
    """Is the daily due on this date?"""
    every = parse_every(expression)
    if every:
        gap = (day - every[1]).days
        return gap >= 0 and gap % every[0] == 0
    days, months, weekdays, day_any, weekday_any = parse(expression)
    if day.month not in months:
        return False
    day_ok = day.day in days
    weekday_ok = (day.isoweekday() % 7) in weekdays
    if not day_any and not weekday_any:
        return day_ok or weekday_ok      # like cron: one of the two is enough
    return day_ok and weekday_ok


def upcoming(expression, start, count=5):
    """The next dates from a start date on (at most 2 years ahead)."""
    check(expression)
    dates, day = [], start
    while len(dates) < count and day < start + timedelta(days=730):
        if matches(expression, day):
            dates.append(day)
        day += timedelta(days=1)
    return dates


def has_gaps(expression, start):
    """Is there a day within a year from `start` on which it is not due?"""
    return not all(matches(expression, start + timedelta(days=i)) for i in range(366))


def frequency(expression, start):
    """How often per day on average (0 to 1), estimated over 8 weeks.
    An interval is exact: 8 weeks would see "every 90 days" either once or never."""
    every = parse_every(expression)
    if every:
        return 1 / every[0]
    return sum(matches(expression, start + timedelta(days=i)) for i in range(56)) / 56


def describe(expression):
    """The parts of the rhythm for the app, which turns them into a short text
    ("Mon, Wed, Fri") in the chosen language. An empty list means "any".
    An interval gives {"every": 3, "anchor": "2026-12-16"} instead.
    Returns None for an invalid expression."""
    try:
        every = parse_every(expression)
        if every:
            return {"every": every[0], "anchor": every[1].isoformat()}
        days, months, weekdays, day_any, weekday_any = parse(expression)
    except ValueError:
        return None
    return {
        "days": [] if day_any else sorted(days),
        "weekdays": [] if weekday_any else sorted({w or 7 for w in weekdays}),
        "months": [] if len(months) == 12 else sorted(months),
    }
