"""Draws the activity tracker on my profile from GitHub's API.

    GITHUB_TOKEN=... python3 tracker/tracker.py out/

The totals and blocks are GitHub's own daily contribution counts, which include
private repositories as plain numbers because that is switched on for my profile.
The list underneath shows public commits only. If any request fails it stops, so
the last good picture stays up.
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

USER, ZONE = 'mzyazuan12', ZoneInfo('America/Chicago')
WEEKS = 18  # how much of the year the blocks show
GLYPHS = json.loads((Path(__file__).parent / 'glyphs.json').read_text())
EASE = 'cubic-bezier(.16,1,.3,1)'


def get(path, **query):
    url = f'https://api.github.com/{path}?{urllib.parse.urlencode(query)}'
    head = {'Accept': 'application/vnd.github+json', 'User-Agent': 'profile-commit-tracker'}
    if os.environ.get('GITHUB_TOKEN'):
        head['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 409:  # an empty repository
                return []
            if e.code < 500 or attempt == 2:
                raise
        except urllib.error.URLError:
            if attempt == 2:
                raise
        time.sleep(2 * (attempt + 1))


def pages(path, **query):
    page = 1
    while True:
        rows = get(path, per_page=100, page=page, **query)
        yield from rows
        if len(rows) < 100:
            return
        page += 1


def calendar():
    query = 'query($u:String!){user(login:$u){contributionsCollection{restrictedContributionsCount contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}}}}'
    ask = urllib.request.Request('https://api.github.com/graphql', json.dumps({'query': query, 'variables': {'u': USER}}).encode(),
                                 {'Authorization': 'Bearer ' + os.environ['GITHUB_TOKEN'], 'User-Agent': 'profile-commit-tracker'})
    with urllib.request.urlopen(ask, timeout=30) as r:
        found = json.load(r)['data']['user']['contributionsCollection']
    print(found['contributionCalendar']['totalContributions'], 'contributions,', found['restrictedContributionsCount'], 'of them private')
    days = {date.fromisoformat(d['date']): d['contributionCount'] for w in found['contributionCalendar']['weeks'] for d in w['contributionDays']}
    return found['contributionCalendar']['totalContributions'], days


def collect(now):
    since = (now - timedelta(days=371)).astimezone(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    found = {}

    def add(row, repo):
        when = datetime.fromisoformat(row['commit']['author']['date'].replace('Z', '+00:00')).astimezone(ZONE)
        found[row['sha']] = {'at': when, 'repo': repo, 'text': row['commit']['message'].split('\n')[0].strip()}

    for repo in pages(f'users/{USER}/repos', type='owner'):
        if not repo['fork'] and not repo['private'] and repo['pushed_at'] and repo['pushed_at'] > since:
            for row in pages(f'repos/{repo["full_name"]}/commits', author=USER, since=since):
                add(row, repo['name'])
    for row in get('search/commits', q=f'author:{USER} -user:{USER} author-date:>{since[:10]}', per_page=100)['items']:
        add(row, row['repository']['full_name'])
    return sorted(found.values(), key=lambda c: c['at'], reverse=True)


# ---- drawing

def width(text, size, face='text'):
    return sum(GLYPHS[face].get(c, [0])[0] for c in text) * size / 1000


def fit(text, size, room):
    text = ''.join(c for c in text if c in GLYPHS['text'])
    if width(text, size) <= room:
        return text
    while text and width(text + '...', size) > room:
        text = text[:-1]
    return text.rstrip() + '...'


class Picture:
    def __init__(self):
        self.used, self.body = set(), []

    def glyph(self, c, face):
        self.used.add((c, face))
        return f'{face[0]}{ord(c)}'

    def text(self, x, y, text, size, fill='#fff', face='text', end=False, tight=0):
        if end:
            x -= width(text, size, face)
        at, out = 0, []
        for c in text:
            if c not in GLYPHS[face]:
                continue
            if c != ' ':
                out.append(f'<use href="#{self.glyph(c, face)}" x="{at}"/>')
            at += GLYPHS[face][c][0] + tight
        return f'<g transform="translate({x:.1f} {y:.1f}) scale({size / 1000})" fill="{fill}">{"".join(out)}</g>'

    def roll(self, x, y, number, size):
        """Digits that roll up to the number like a counter, once."""
        out, tight = [], -28
        for i, c in enumerate(f'{number:,}'):
            wide = GLYPHS['big'][c][0]
            if c == ',':
                out.append(f'<g transform="translate({x:.1f} {y})"><use class="in" href="#{self.glyph(c, "big")}" transform="scale({size / 1000})"/></g>')
            else:
                strip = ''.join(f'<use href="#{self.glyph(str(n), "big")}" y="{-1000 * n}" x="{(wide - GLYPHS["big"][str(n)][0]) / 2:.0f}"/>' for n in range(int(c) + 1))
                out.append(f'<g transform="translate({x:.1f} {y}) scale({size / 1000})"><g transform="translate(0 {1000 * int(c)})"><g class="roll" style="--y:{-1000 * int(c) - 900}px;animation-delay:{.12 * i:.2f}s">{strip}</g></g></g>')
            x += (wide + tight) * size / 1000
        return ''.join(out), x

    def defs(self):
        return ''.join(f'<path id="{f[0]}{ord(c)}" transform="scale(1 -1)" d="{GLYPHS[f][c][1]}"/>' for c, f in sorted(self.used))


def mix(a, b, t):
    return '#' + ''.join(f'{round(int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t):02x}' for i in (1, 3, 5))


def shade(level):
    return mix('#2a5aa8', '#78b0ff', level / .5) if level < .5 else mix('#78b0ff', '#ffffff', (level - .5) / .5)


def skyline(per_day, today, ox, oy, u, v, tall):
    """The last WEEKS weeks as blocks, one a day: weeks run right, weekdays run toward you."""
    first = today - timedelta(days=(today.weekday() + 1) % 7 + 7 * (WEEKS - 1))
    top = max((n for d, n in per_day.items() if d >= first), default=1)
    flat, bars, months, shown = '', [], [], None
    day = first
    while day <= today:
        n = (day - first).days
        w, d = divmod(n, 7)
        x, y = ox + w * u[0] + d * v[0], oy + w * u[1] + d * v[1]
        a, b = (u[0] * .84, u[1] * .84), (v[0] * .84, v[1] * .84)
        count = per_day.get(day, 0)
        if day == today:
            ring = (x + (a[0] + b[0]) / 2, y + (a[1] + b[1]) / 2)
        if not count and day != today:
            flat += f'M{x:.1f} {y:.1f}l{a[0]:.1f} {a[1]:.1f}l{b[0]:.1f} {b[1]:.1f}l{-a[0]:.1f} {-a[1]:.1f}z'
        else:
            level = (count / top) ** .5
            h = max(3, tall * level)
            c = '#ff9a63' if day == today else shade(level)
            left, right = (x + b[0], y + b[1]), (x + a[0] + b[0], y + a[1] + b[1])
            bars.append(
                f'<g class="bar" style="transform-origin:{x:.0f}px {y + b[1]:.0f}px;animation-delay:{w * .11 + d * .04:.2f}s">'
                f'<path fill="{mix(c, "#000000", .38)}" d="M{left[0]:.1f} {left[1]:.1f}l{a[0]:.1f} {a[1]:.1f}v{-h:.1f}l{-a[0]:.1f} {-a[1]:.1f}z"/>'
                f'<path fill="{mix(c, "#000000", .62)}" d="M{right[0]:.1f} {right[1]:.1f}l{-b[0]:.1f} {-b[1]:.1f}v{-h:.1f}l{b[0]:.1f} {b[1]:.1f}z"/>'
                f'<path fill="{c}" d="M{x:.1f} {y - h:.1f}l{a[0]:.1f} {a[1]:.1f}l{b[0]:.1f} {b[1]:.1f}l{-a[0]:.1f} {-a[1]:.1f}z"/></g>')
        if d == 6 and day.month != shown and day.day <= 7:
            months.append((x + b[0], y + b[1], day.strftime('%b')))
            shown = day.month
        day += timedelta(days=1)
    return flat, ''.join(bars), months, ring


def ago(at, now):
    if at.date() == now.date():
        return 'Today ' + at.strftime('%-I:%M %p')
    if at.date() == (now - timedelta(days=1)).date():
        return 'Yesterday ' + at.strftime('%-I:%M %p')
    return at.strftime('%-d %b %-I:%M %p')


def draw(commits, total, per_day, now, small=False):
    today = now.date()
    week = sum(n for d, n in per_day.items() if d > today - timedelta(days=7))
    best = max(per_day, key=lambda d: (per_day[d], d), default=today)
    stats = [('Today', per_day.get(today, 0)), ('Last 7 days', week), (f'Best day, {best.strftime("%-d %b")}', per_day.get(best, 0))]
    p = Picture()
    W, H, pad, size = (640, 660, 24, 24) if small else (1200, 484, 30, 21)
    soft, out = '#a3a3a3', []

    number, _ = p.roll(pad - 4, 122 if small else 132, total, 134 if small else 148)
    clip = f'<clipPath id="c"><rect width="{W}" height="{133 if small else 143}"/></clipPath>'
    out.append(f'<g clip-path="url(#c)" fill="#fff">{number}</g>')
    for i, text in enumerate(('contributions in the last', '12 months, private included')):
        out.append(p.text(pad, (166 if small else 176) + i * (size + 6), text, size, soft))
    for i, (name, n) in enumerate(stats):
        if small:
            x, y = W - pad, 58 + i * 48
            out.append(p.text(x, y, f'{n:,}', 34, '#ff9a63' if i == 0 else '#fff', end=True) + p.text(x - 74, y, name, 22, soft, end=True))
        else:
            y = 252 + i * 35
            out.append(p.text(pad + 64, y, f'{n:,}', 28, '#ff9a63' if i == 0 else '#fff', end=True) + p.text(pad + 82, y, name, size, soft))
    if small:
        grid = skyline(per_day, today, 142, 310, (25.6, 3.2), (-16.5, 9), 84)
        rows, first, step = 2, 508, 72
    else:
        grid = skyline(per_day, today, 510, 154, (36.2, 4.1), (-19, 10.6), 104)
        rows, first, step = 3, 372, 31
    flat, bars, months, ring = grid
    out.append(f'<path fill="#191b1f" d="{flat}"/>')
    out.append(f'<ellipse class="ring" cx="{ring[0]:.1f}" cy="{ring[1]:.1f}" rx="{32 if small else 42}" ry="{16 if small else 21}" style="transform-origin:{ring[0]:.0f}px {ring[1]:.0f}px"/>')
    out.append(bars)
    for x, y, name in months:
        out.append(p.text(x - 4, y + 25, name, 19, '#8a8a8a'))
    for i, c in enumerate(commits[:rows]):
        y, late = first + i * step, f'style="animation-delay:{.9 + .12 * i:.2f}s"'
        if small:
            line = (p.text(pad, y, fit(c['repo'], 24, 340), 24, '#78b0ff') + p.text(W - pad, y, ago(c['at'], now), 20, soft, end=True)
                    + p.text(pad, y + 30, fit(c['text'], 24, W - 2 * pad), 24))
        else:
            line = (p.text(pad, y, ago(c['at'], now), 20, soft) + p.text(pad + 206, y, fit(c['repo'], 20, 250), 20, '#78b0ff')
                    + p.text(pad + 476, y, fit(c['text'], 20, W - 2 * pad - 476), 20))
        out.append(f'<g class="line" {late}>{line}</g>')
    out.append(p.text(pad, H - 18, f'Latest public commits. Checked {now.strftime("%-d %b, %-I:%M %p")} Texas time.', 19 if small else 18, '#8a8a8a'))

    label = escape(f'{total:,} contributions in the last 12 months, private included, {stats[0][1]} today, {week} in the last 7 days', {'"': '&quot;'})
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" role="img" aria-label="{label}"><defs>{p.defs()}{clip}</defs><style>
.roll{{animation:roll 2.6s {EASE} backwards}}@keyframes roll{{from{{transform:translateY(calc(-1*var(--y)))}}}}
.in{{animation:in 1.6s 1s backwards}}@keyframes in{{from{{opacity:0}}}}
.bar{{animation:bar 16s linear infinite backwards}}@keyframes bar{{0%{{transform:scaleY(.02);animation-timing-function:{EASE}}}8%,93%{{transform:none;animation-timing-function:cubic-bezier(.6,0,.8,.3)}}97%,100%{{transform:scaleY(.02)}}}}
.ring{{fill:none;stroke:#ff9a63;stroke-width:1.5;animation:ring 4s ease-out infinite}}@keyframes ring{{from{{transform:scale(.3);opacity:.9}}to{{transform:scale(1.9);opacity:0}}}}
.line{{animation:line 1s {EASE} backwards}}@keyframes line{{from{{transform:translateY(16px);opacity:0}}}}
</style><rect width="{W}" height="{H}" fill="#000"/>{"".join(out)}</svg>'''


if __name__ == '__main__':
    out = Path(sys.argv[1] if len(sys.argv) > 1 else 'out')
    now = datetime.now(ZONE)
    commits = collect(now)
    if not commits:
        sys.exit('No commits came back, keeping the last picture.')
    total, per_day = calendar()
    out.mkdir(parents=True, exist_ok=True)
    for name, small in (('commits', False), ('commits-small', True)):
        svg = draw(commits, total, per_day, now, small)
        (out / f'{name}.svg').write_text(svg)
        # For people who turned motion off.
        (out / f'{name}-still.svg').write_text(svg.replace('</style>', '*{animation:none!important}.ring{display:none}</style>'))
    print(len(commits), 'commits, latest', commits[0]['at'].isoformat(), commits[0]['repo'])
