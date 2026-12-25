#!/usr/bin/env python3
"""Prospect Watch updater (no Claude needed).

Reads follow.json (who to follow), pulls schedules, scores, player game lines,
season stats and standings from the NHL and HockeyTech (AHL/OHL/WHL) feeds, and
writes data.json for the page, plus one calendar (.ics) file per tab. Leagues it can't read yet (NCAA) keep whatever
is already in data.json. From Dec 1 to Jan 12 it also reads the World Juniors
from Hockey Canada (plus wjc_lines.json). Standard library only.

  python update.py            normal run
  python update.py --probe    also write probe.json (the shape of every feed
                              response) to help fix field names
  python update.py --calendars  only rebuild the calendar (.ics) files from
                              the current data.json, without downloading
"""
import datetime as dt, html, json, pathlib, re, sys, time, unicodedata, urllib.parse, urllib.request
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parent
BC = dt.timezone(dt.timedelta(hours=-7))  # British Columbia: UTC-7 all year from 2026
NHL = "https://api-web.nhle.com/v1"
HT_URL = "https://lscluster.hockeytech.com/feed/"
HT = {  # public keys embedded in each league's own site
    "AHL": {"code": "ahl", "key": "50c2cd9b5e18e390", "game": "https://theahl.com/stats/game-center/{}",
            "player": "https://theahl.com/stats/player/{}"},
    "OHL": {"code": "ohl", "key": "2976319eb44abe94", "game": "https://chl.ca/ohl/gamecentre/{}/",
            "player": "https://chl.ca/ohl/players/{}/"},
    "WHL": {"code": "whl", "key": "41b145a848f4bd67", "game": "https://chl.ca/whl/gamecentre/{}/",
            "player": "https://chl.ca/whl/players/{}/"},
}
CHN = "https://www.collegehockeynews.com"
CHN_TEAMS = {  # College Hockey News page for each school (a player's ids.chnTeam in follow.json overrides)
    "boston university": "Boston-University/10", "university of michigan": "Michigan/31",
    "michigan state university": "Michigan-State/32", "denver pioneers": "Denver/20",
}
CHN_ZONES = {"ET": "America/New_York", "CT": "America/Chicago", "MT": "America/Denver",
             "PT": "America/Los_Angeles", "AT": "America/Anchorage"}
MONTHS = {m: i + 1 for i, m in enumerate("January February March April May June July August September October November December".split())}
PROBE, WARN = {}, []


# ---------- small helpers ----------
def warn(msg):
    WARN.append(msg)
    print("WARN:", msg, file=sys.stderr)


def shape(o, depth=0):
    if isinstance(o, dict):
        return {k: shape(v, depth + 1) for k, v in list(o.items())[:80]} if depth < 5 else "{...}"
    if isinstance(o, list):
        return [shape(x, depth + 1) for x in o[:3]] + ["... %d items" % len(o)] if o else []
    return str(o)[:60]


def fetch_json(url, label):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "prospect-watch-updater", "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                data = json.loads(r.read().decode("utf-8", "replace"))
            PROBE.setdefault(label, shape(data))
            return data
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("%s failed: %s" % (label, last))


def norm(s):
    s = unicodedata.normalize("NFD", str(s or ""))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").lower()
    return re.sub(r"[^a-z0-9 ]", "", s).strip()


def g(d, *names, default=None):
    """First non-empty value among several possible field names."""
    for n in names:
        v = d.get(n)
        if v not in (None, ""):
            return v
    return default


def num(v):
    try:
        return int(float(str(v).replace("+", "").strip()))
    except (TypeError, ValueError):
        return None


def find_dicts(o, *alts):
    """Every dict (at any depth) that has at least one key from each group in alts."""
    if isinstance(o, dict):
        if all(any(k in o for k in grp) for grp in alts):
            yield o
        for v in o.values():
            yield from find_dicts(v, *alts)
    elif isinstance(o, list):
        for v in o:
            yield from find_dicts(v, *alts)


def to_bc(iso):
    """ISO time with offset (or Z) -> (date, time) in Vancouver."""
    t = dt.datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
    if t.tzinfo is None:
        return t.strftime("%Y-%m-%d"), None
    t = t.astimezone(BC)
    return t.strftime("%Y-%m-%d"), t.strftime("%H:%M")


def ordinal(n):
    n = int(n)
    return "%d%s" % (n, "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th"))


def secs(v):
    """Ice time like '58:32' in seconds (0 if there's none)."""
    m, _, x = str(v or "").partition(":")
    return int(m) * 60 + int(x or 0) if m.isdigit() and (x or "0").isdigit() else 0


def settled(gm, hours=8):
    """True once a finished game's player stats have had time to come in."""
    start = dt.datetime.fromisoformat("%sT%s" % (gm["d"], gm.get("t") or "23:59")).replace(tzinfo=BC)
    return dt.datetime.now(BC) - start > dt.timedelta(hours=hours)


def result(f, a, ot=None):
    s = {"f": f, "a": a, "res": "W" if f > a else "L"}
    if ot:
        s["ot"] = ot
    return s


# ---------- NHL ----------
def nhl_games(abbrev, season8):
    data = fetch_json("%s/club-schedule-season/%s/%s" % (NHL, abbrev, season8), "nhl.schedule")
    out = []
    for x in data.get("games", []):
        if x.get("gameType") != 2:  # regular season only
            continue
        home = x["homeTeam"]["abbrev"] == abbrev
        us, them = (x["homeTeam"], x["awayTeam"]) if home else (x["awayTeam"], x["homeTeam"])
        place = (them.get("placeName") or {}).get("default", them.get("abbrev"))
        if place == "New York":
            place = "NY " + (them.get("commonName") or {}).get("default", "")
        d, t = to_bc(x["startTimeUTC"])
        gm = {"team": None, "gid": str(x["id"]), "d": d, "t": t, "opp": place, "home": home}
        if x.get("gameState") in ("OFF", "FINAL") and us.get("score") is not None:
            last = (x.get("gameOutcome") or {}).get("lastPeriodType")
            gm["score"] = result(us["score"], them["score"], last if last in ("OT", "SO") else None)
            if x.get("gameCenterLink"):
                gm["box"] = "https://www.nhl.com" + x["gameCenterLink"]
        out.append(gm)
    return out


def nhl_record(abbrev, today):
    data = fetch_json(NHL + "/standings/now", "nhl.standings")
    for r in data.get("standings", []):
        if (r.get("teamAbbrev") or {}).get("default") == abbrev:
            return {"w": r.get("wins"), "l": r.get("losses"), "otl": r.get("otLosses"), "pts": r.get("points"),
                    "gp": r.get("gamesPlayed"),
                    "standing": "%s %s" % (ordinal(r.get("divisionSequence", 0)), r.get("divisionName", "")),
                    "asOf": today}
    raise RuntimeError("team %s not in NHL standings" % abbrev)


def nhl_player_id(abbrev, name):
    data = fetch_json("%s/roster/%s/current" % (NHL, abbrev), "nhl.roster")
    for grp in ("forwards", "defensemen", "goalies"):
        for p in data.get(grp, []):
            full = "%s %s" % ((p.get("firstName") or {}).get("default", ""), (p.get("lastName") or {}).get("default", ""))
            if norm(full) == norm(name):
                return str(p["id"])
    return None


def nhl_gamelog(pid, season8, goalie):
    data = fetch_json("%s/player/%s/game-log/%s/2" % (NHL, pid, season8), "nhl.gamelog")
    out = {}
    for r in data.get("gameLog", []):
        if goalie:
            sa, ga = num(r.get("shotsAgainst")), num(r.get("goalsAgainst"))
            line = {"sv": None if sa is None or ga is None else sa - ga, "ga": ga, "min": r.get("toi"),
                    "dec": r.get("decision")}
        else:
            line = {"g": num(r.get("goals")), "a": num(r.get("assists")), "pts": num(r.get("points")),
                    "pm": num(r.get("plusMinus")), "sog": num(r.get("shots")), "pim": num(r.get("pim"))}
        out[str(r.get("gameId"))] = {k: v for k, v in line.items() if v is not None}
    return out


# ---------- HockeyTech (AHL, OHL, WHL) ----------
def ht(league, label, **params):
    q = {"feed": "modulekit", "fmt": "json", "lang": "en", "client_code": HT[league]["code"], "key": HT[league]["key"]}
    q.update(params)
    return fetch_json(HT_URL + "?" + urllib.parse.urlencode(q), "%s.%s" % (league.lower(), label))


def ht_season(league, season):
    """Id of the regular season for a label like '2026-27'."""
    start = season.split("-")[0]
    rows = list(find_dicts(ht(league, "seasons", view="seasons"), ("season_id",), ("season_name",)))
    regular = [r for r in rows if str(r.get("playoff")) == "0" and str(r.get("career")) == "1"
               and "regular" in str(r.get("season_name")).lower()]
    for r in regular:
        if start in str(r.get("season_name")) or str(r.get("start_date", "")).startswith(start):
            return str(r["season_id"])
    if regular:
        return str(regular[0]["season_id"])
    raise RuntimeError("no regular season found for %s %s" % (league, season))


_TEAMS = {}


def ht_teams(league, sid):
    if (league, sid) not in _TEAMS:
        data = ht(league, "teams", view="teamsbyseason", season_id=sid)
        _TEAMS[(league, sid)] = list(find_dicts(data, ("id", "team_id"), ("name", "nickname")))
    return _TEAMS[(league, sid)]


def ht_team_id(league, sid, name):
    rows = ht_teams(league, sid)
    want = norm(name)
    for r in rows:
        names = {norm(r.get("name")), norm("%s %s" % (r.get("city", ""), r.get("nickname", "")))}
        if want in names:
            return str(g(r, "id", "team_id")), g(r, "code", "team_code")
    for r in rows:  # looser: nickname contained in the wanted name
        nick = norm(r.get("nickname"))
        if nick and nick in want and norm(r.get("city")) in want:
            return str(g(r, "id", "team_id")), g(r, "code", "team_code")
    raise RuntimeError("team '%s' not found in %s (have: %s)" % (name, league, ", ".join(sorted(str(r.get("name")) for r in rows))[:300]))


def ht_games(league, sid, tid):
    data = ht(league, "schedule", view="schedule", team_id=tid, season_id=sid)
    out, seen = [], set()
    for x in find_dicts(data, ("game_id", "id"), ("home_team",), ("visiting_team",)):
        gid = str(g(x, "game_id", "id"))
        if gid in seen:
            continue
        seen.add(gid)
        home = str(x.get("home_team")) == str(tid)
        opp = g(x, "visiting_team_city", "visiting_team_name") if home else g(x, "home_team_city", "home_team_name")
        iso = g(x, "GameDateISO8601", "game_date_iso_8601")
        try:
            d, t = to_bc(iso) if iso else (g(x, "date_played"), None)
        except ValueError:
            d, t = g(x, "date_played"), None
        gm = {"team": None, "gid": gid, "d": d, "t": t, "opp": opp, "home": home}
        status = str(g(x, "game_status", default=""))
        hs, vs = num(x.get("home_goal_count")), num(x.get("visiting_goal_count"))
        final = str(x.get("final")) == "1" or str(x.get("status")) == "4" or status.lower().startswith("final")
        if final and hs is not None and vs is not None and (hs or vs or status.lower().startswith("final")):
            ot = "SO" if str(x.get("shootout")) == "1" or "SO" in status else \
                 "OT" if str(x.get("overtime")) == "1" or "OT" in status else None
            gm["score"] = result(hs, vs, ot) if home else result(vs, hs, ot)
            gm["box"] = HT[league]["game"].format(gid)
        out.append(gm)
    if not out:
        raise RuntimeError("no games parsed from %s schedule (team %s)" % (league, tid))
    return out


def ht_player_id(league, sid, tid, name):
    data = ht(league, "roster", view="roster", team_id=tid, season_id=sid)
    want = norm(name)
    for p in find_dicts(data, ("player_id", "id"), ("name", "last_name")):
        full = g(p, "name") or "%s %s" % (p.get("first_name", ""), p.get("last_name", ""))
        if norm(full) == want:
            return str(g(p, "player_id", "id"))
    return None


def ht_gamelog(league, sid, pid, goalie):
    data = ht(league, "gamelog", view="player", category="gamebygame", player_id=pid, season_id=sid)
    out = {}
    for r in find_dicts(data, ("game_id", "id"), ("goals", "saves", "goals_against")):
        if goalie:
            sv, ga = num(r.get("saves")), num(r.get("goals_against"))
            line = {"sv": sv, "ga": ga, "min": g(r, "minutes", "minutes_played"),
                    "dec": "W" if str(r.get("win")) == "1" else "L" if str(r.get("loss")) == "1" else None}
        else:
            line = {"g": num(r.get("goals")), "a": num(r.get("assists")), "pts": num(r.get("points")),
                    "pm": num(r.get("plus_minus")), "sog": num(r.get("shots")), "pim": num(r.get("penalty_minutes"))}
        out[str(g(r, "game_id", "id"))] = {k: v for k, v in line.items() if v is not None}
    return out


def ht_record(league, sid, tid, today):
    rows = []
    for params in ({"view": "statviewtype", "type": "standings", "stat": "conference"}, {"view": "standings"}):
        try:
            rows = list(find_dicts(ht(league, "standings", season_id=sid, **params), ("team_id",), ("wins",)))
        except RuntimeError:
            rows = []
        if rows:
            break
    me = next((r for r in rows if str(r.get("team_id")) == str(tid)), None)
    if not me:
        raise RuntimeError("team %s not in %s standings" % (tid, league))
    # The division comes from the league's team list; the standings rows are grouped by conference.
    divs = {str(g(r, "id", "team_id")): g(r, "division_long_name", "division_short_name", default="")
            for r in ht_teams(league, sid)}
    div = divs.get(str(tid), "")

    def pts(r):
        return num(r.get("points")) or 0

    def order(r):  # the AHL ranks by points percentage, junior leagues by points
        gp = num(r.get("games_played")) or 0
        return (-(pts(r) / gp if gp else 0) if league == "AHL" else -pts(r), -(num(r.get("wins")) or 0))

    seen, same = set(), []
    for r in rows:
        rid = str(r.get("team_id"))
        if rid not in seen and div and divs.get(rid) == div:
            seen.add(rid)
            same.append(r)
    same.sort(key=order)
    rank = next((i + 1 for i, r in enumerate(same) if str(r.get("team_id")) == str(tid)), None)
    short = div[:-len(" Division")] if div.endswith(" Division") and len(div) > 13 else div
    otl = (num(me.get("ot_losses")) or 0) + (num(me.get("shootout_losses")) or 0)
    return {"w": num(me.get("wins")), "l": num(me.get("losses")), "otl": otl, "pts": num(me.get("points")),
            "gp": num(me.get("games_played")), "standing": ("%s %s" % (ordinal(rank), short)) if rank else "",
            "asOf": today}


# ---------- NCAA (College Hockey News pages; there is no data feed) ----------
def fetch_text(url, label):
    last = None
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={
                "User-Agent": "Mozilla/5.0 (compatible; prospect-watch; +https://github.com/timtruong495/prospect-watch)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.read().decode("utf-8", "replace")
        except Exception as e:  # noqa: BLE001
            last = e
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("%s failed: %s" % (label, last))


def clean(fragment):
    t = html.unescape(re.sub(r"<[^>]+>", " ", fragment))
    t = t.replace("‑", "-").replace("‐", "-").replace("–", "-").replace("\xa0", " ")
    return re.sub(r"\s+", " ", t).strip()


def table_rows(page):
    return re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.S | re.I)


def ncaa_games(slug):
    page = fetch_text("%s/schedules/team/%s" % (CHN, slug), "chn.schedule")
    out, ym, samples, seen = [], None, [], set()
    for rh in table_rows(page):
        tx = clean(rh).replace("-->", "").strip()
        mm = re.match(r"^(%s)\s+(\d{4})\b" % "|".join(MONTHS), tx)
        if mm:
            ym = (int(mm.group(2)), MONTHS[mm.group(1)])
            continue
        m = re.match(r"^(\d{1,2})\s+(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun)[a-z]*\.?\s+(.*)$", tx)
        if not m or not ym:
            continue
        if len(samples) < 12:
            samples.append(tx[:160])
        day, rest, score = int(m.group(1)), m.group(2), None
        rest = re.sub(r"^\d+\s+(?=[WLT]\s+\d+\s*-\s*\d+\s)", "", rest)  # footnote number before the result
        r = re.match(r"^([WLT])\s+(\d+)\s*-\s*(\d+)\s*((?:\d?ot|so)\b)?\s*(.*)$", rest, re.I)
        if r:
            ot = (r.group(4) or "").lower()
            score = result(int(r.group(2)), int(r.group(3)), "SO" if ot == "so" else "OT" if ot else None)
            score["res"] = r.group(1).upper()
            rest = r.group(5)
        rest = re.sub(r"^\d+\s+(?=vs\.? |at )", "", rest)  # footnote number before the opponent
        home = True
        if rest.startswith("at "):
            home, rest = False, rest[3:]
        elif re.match(r"vs\.? ", rest):
            home, rest = None, re.sub(r"^vs\.? ", "", rest)
        tm = re.search(r"\b(\d{1,2}):(\d{2})\s+([A-Z]T)\b", rest)
        opp = rest[:tm.start()] if tm else re.split(r"\s+(?:Box|Preview|Metrics|Recap|TBA|TBD)\b", rest)[0]
        ex = "(ex)" in opp
        opp = re.split(r"\((?:nc|ex)\)|-->", opp)[0]  # anything after the marker is TV listings
        opp = re.sub(r"(?:\s+(?:BTN\+?|B1G\+|ESPN[U2+]?|NESN\+?|TSN\+?|Peacock|NCHC\.tv|FloHockey|Midco\S*|Altitude\S*|CBSSN|SportsNet\S*|\S+\.tv))+$", "", opp)
        opp = re.sub(r"^#?\d+\s+", "", opp).strip(" *")
        d, t = "%04d-%02d-%02d" % (ym[0], ym[1], day), None
        if tm and tm.group(3) in CHN_ZONES:
            h = int(tm.group(1))
            h = h + 12 if h < 11 else h  # the page gives no AM/PM; games before 11 are evening or afternoon
            local = dt.datetime(ym[0], ym[1], day, h, int(tm.group(2)), tzinfo=ZoneInfo(CHN_ZONES[tm.group(3)]))
            d, t = to_bc(local.isoformat())
        bx = re.search(r'href="([^"]*/box/final/[^"]+)"', rh)
        gid = bx.group(1) if bx else "%04d%02d%02d-%s" % (ym[0], ym[1], day, norm(opp))
        if gid in seen or not opp:
            continue
        seen.add(gid)
        gm = {"team": None, "gid": gid, "d": d, "t": t, "opp": opp, "home": home}
        if ex:
            gm["ex"], gm["note"] = True, "Exhibition"
        if score:
            gm["score"] = score
            if bx:
                gm["box"] = bx.group(1) if bx.group(1).startswith("http") else CHN + bx.group(1)
        out.append(gm)
    PROBE.setdefault("chn.schedule", {"rows": samples, "parsed": len(out)})
    if not out:
        i = page.find("Box")
        PROBE["chn.schedule.raw"] = page[max(0, i - 1500):i + 1500] if i >= 0 else page[:3000]
        raise RuntimeError("no games parsed from the College Hockey News schedule (%s)" % slug)
    return out


def ncaa_box(url, wanted):
    """Stat lines for the wanted players {normalised name: key} from one box score page."""
    page = fetch_text(url, "chn.box")
    found, skaters, samples = {}, 0, []
    for rh in table_rows(page):
        cells = [clean(c) for c in re.findall(r"<t[dh]\b[^>]*>(.*?)</t[dh]>", rh, re.S | re.I)]
        if len(cells) < 8 or num(cells[1]) is None or num(cells[3]) is None or not re.match(r"\d+:\d\d", cells[6]):
            continue
        skaters += 1
        if len(samples) < 3:
            samples.append(cells[:9])
        key = wanted.get(norm(cells[0])) or next((k for n, k in wanted.items() if n and n in norm(cells[0])), None)
        if key:
            line = {"g": num(cells[1]), "a": num(cells[2]), "pts": num(cells[3]), "pm": num(cells[4]),
                    "sog": num(cells[5]), "pim": num(cells[7])}
            found[key] = {k: v for k, v in line.items() if v is not None}
    PROBE.setdefault("chn.box", {"url": url, "skater_rows": skaters, "rows": samples})
    if skaters < 10:
        i = page.find("TOI")
        PROBE.setdefault("chn.box.raw", page[max(0, i - 800):i + 2200] if i >= 0 else page[:3000])
    return found, skaters


def ncaa_fill_lines(team_name, games, keys_by_name, budget):
    """Read box scores for games whose tracked players haven't been read yet. Returns fetches used."""
    keys, used, bad = sorted(keys_by_name.values()), 0, 0
    for gm in games:
        if not gm.get("score") or not gm.get("box") or gm.get("ex") or set(keys) <= set(gm.get("bxp", [])):
            continue
        if used >= budget:
            break
        used += 1
        try:
            found, skaters = ncaa_box(gm["box"], keys_by_name)
        except Exception as e:  # noqa: BLE001
            warn("%s: box score not read (%s)" % (team_name, e))
            break
        time.sleep(0.5)
        if skaters < 10:
            bad += 1
            continue
        lines = gm.setdefault("lines", {})
        for key in keys:
            if key in found:
                lines[key] = found[key]
            elif key not in lines:
                lines[key] = {"dnp": True}
        gm["bxp"] = keys
    if bad:
        warn("%s: %d box score(s) could not be understood" % (team_name, bad))
    return used


# ---------- putting it together ----------
def season_stats(lines_by_game, games, goalie, league, team_name, url):
    """Season totals with the current team, summed from the game lines."""
    played = [(gm["d"], lines_by_game[gm["gid"]]) for gm in games if gm.get("score") and gm["gid"] in lines_by_game]
    if not played:
        return None
    st = {"gp": len(played), "league": league, "team": team_name, "asOf": max(d for d, _ in played),
          "src": league + " official stats", "url": url}
    if goalie:
        sv = sum(l.get("sv") or 0 for _, l in played)
        ga = sum(l.get("ga") or 0 for _, l in played)
        st.update(w=sum(1 for _, l in played if l.get("dec") == "W"), l=sum(1 for _, l in played if l.get("dec") == "L"))
        if sv + ga:
            st["svpct"] = ("%.3f" % (sv / (sv + ga))).lstrip("0")
        ice = [secs(l.get("min")) for _, l in played]
        if all(ice):  # goals against per 60 minutes, only when every game has its ice time
            st["gaa"] = "%.2f" % (ga * 3600 / sum(ice))
    else:
        for k in ("g", "a", "pts", "pim", "pm"):
            st[k] = sum(l.get(k) or 0 for _, l in played)
    return st


# ---------- World Juniors (Hockey Canada's tournament pages) ----------
# Hockey Canada's schedule page carries the whole tournament as built-in page
# data: every game, time and score, plus full box scores for Canada's games
# only. For other games, single-game pages list each team's lineup (used to
# find which country a followed player is on), and stat lines come from
# wjc_lines.json, which Claude's news task fills in from game reports.
WJC_BASE = "https://www.hockeycanada.ca/en-ca/team-canada/men/junior/{season}/world-championship/stats/"
WJC_SHOW = ((12, 1), (1, 12))  # the World Juniors tab exists from Dec 1 to Jan 12
WJC_SCANS = 8  # most single-game pages read per run (each is read once)


def wjc_year(today):
    """Tournament year if today is inside the World Juniors window, else None."""
    d = dt.date.fromisoformat(today)
    if (d.month, d.day) >= WJC_SHOW[0]:
        return d.year + 1
    if (d.month, d.day) <= WJC_SHOW[1]:
        return d.year
    return None


def wjc_season(year):
    return "%d-%02d" % (year - 1, year % 100)


def wjc_page_data(body, key):
    """The dict holding key, from a Hockey Canada page's built-in (Next.js) data."""
    m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', body, re.S)
    if not m:
        raise RuntimeError("no built-in data on the page")
    found = next(find_dicts(json.loads(m.group(1)), (key,)), None)
    if found is None:
        raise RuntimeError("no %s in the page data" % key)
    return found


def wjc_team(t):
    t = t or {}
    return {"abbr": t.get("abbr") or "TBD", "name": t.get("name") or "To be decided"}


def wjc_box_lines(gd, game, want, country):
    """Stat lines for followed players from a game's box score (Canada's games)."""
    lines = {}
    named = [s for side in ("home", "away") for s in (gd.get(side + "SkaterStats") or []) if s.get("name")]
    if not named:
        return lines, False
    for side in ("home", "away"):
        abbr = game[side]["abbr"]
        won = game.get("final") and game[side].get("score", 0) > game["away" if side == "home" else "home"].get("score", 0)
        for s in gd.get(side + "SkaterStats") or []:
            k = want.get(norm(s.get("name")))
            if k:
                country[k] = abbr
                line = {"g": num(s.get("goals")), "a": num(s.get("assists")), "pts": num(s.get("points")),
                        "pm": num(s.get("plusMinus")), "pim": num(s.get("pim"))}
                lines[k] = {kk: vv for kk, vv in line.items() if vv is not None}
        for s in gd.get(side + "GoalieStats") or []:
            k = want.get(norm(s.get("name")))
            if not k:
                continue
            country[k] = abbr
            mins = num(s.get("minutesPlayedString")) or 0
            if mins or s.get("start"):
                line = {"sv": num(s.get("saves")), "ga": num(s.get("goalsAgainst")), "min": str(mins)}
                if s.get("start"):
                    line["dec"] = "W" if won else "L"
                lines[k] = {kk: vv for kk, vv in line.items() if vv is not None}
            else:
                lines[k] = {"dnp": True, "why": "backup"}
        for s in gd.get(side + "Scratches") or []:
            k = want.get(norm(s.get("name")))
            if k:
                country[k] = abbr
                lines.setdefault(k, {"dnp": True})
    return lines, True


def wjc_lineups(year, gid, want):
    """Followed players named in a single game's lineups: {player key: country}."""
    body = fetch_text(WJC_BASE.format(season=wjc_season(year)) + "game-summary/%s" % gid, "wjc.game")
    gd = wjc_page_data(body, "GameDetail")["GameDetail"]
    found = {}
    for side, team in (("home", gd.get("homeTeam")), ("away", gd.get("awayTeam"))):
        abbr = (team or {}).get("abbr")
        for key in ("SkaterStats", "GoalieStats", "Scratches"):
            for s in gd.get(side + key) or []:
                k = want.get(norm(s.get("name")))
                if k and abbr:
                    found[k] = abbr
    return found


def wjc_standings(games):
    """Group tables from the preliminary-round games (3 pts a win, 2 an OT/SO win, 1 an OT/SO loss)."""
    prelim = [gm for gm in games if gm["round"].lower().startswith("prelim")]
    group = {}  # team -> set of teams in its group (teams that meet in the preliminary round)
    for gm in prelim:
        a, b = gm["home"]["abbr"], gm["away"]["abbr"]
        merged = group.get(a, {a}) | group.get(b, {b})
        for t in merged:
            group[t] = merged
    tables, seen = [], set()
    for members in group.values():
        if id(members) in seen:
            continue
        seen.add(id(members))
        rows = {t: {"abbr": t, "name": t, "gp": 0, "w": 0, "otw": 0, "otl": 0, "l": 0, "pts": 0, "gf": 0, "ga": 0} for t in members}
        cities = {}
        for gm in prelim:
            if gm["home"]["abbr"] not in members:
                continue
            if gm.get("city"):
                cities[gm["city"]] = cities.get(gm["city"], 0) + 1
            for side, other in (("home", "away"), ("away", "home")):
                r = rows[gm[side]["abbr"]]
                r["name"] = gm[side]["name"]
                if not gm.get("final"):
                    continue
                f, a = gm[side]["score"], gm[other]["score"]
                r["gp"] += 1
                r["gf"] += f
                r["ga"] += a
                won, extra = f > a, bool(gm.get("ot"))
                kind = ("otw" if extra else "w") if won else ("otl" if extra else "l")
                r[kind] += 1
                r["pts"] += {"w": 3, "otw": 2, "otl": 1, "l": 0}[kind]
        order = sorted(rows.values(), key=lambda r: (-r["pts"], -(r["gf"] - r["ga"]), -r["gf"], r["name"]))
        city = max(cities, key=cities.get) if cities else ""
        tables.append({"city": city, "teams": order})
    cities = [t["city"] for t in tables]
    for i, t in enumerate(sorted(tables, key=lambda t: t["city"])):
        t["name"] = ("%s group" % t["city"]) if t["city"] and cities.count(t["city"]) == 1 else "Group %d" % (i + 1)
    return sorted(tables, key=lambda t: t["name"])


def wjc_away(games, abbr):
    """How long a country's players are away from their clubs: {"away": last day, "done": True once their
    tournament is over}. The last day is the tournament's last day while they're still in it."""
    for gm in games:
        if not gm.get("final") or abbr not in (gm["home"]["abbr"], gm["away"]["abbr"]):
            continue
        us, them = ("home", "away") if gm["home"]["abbr"] == abbr else ("away", "home")
        rnd = gm["round"].lower()
        if rnd.startswith(("releg", "bronze", "gold")) or (rnd.startswith("quarter") and gm[us]["score"] < gm[them]["score"]):
            return {"away": gm["d"], "done": True}
    return {"away": max((gm["d"] for gm in games if gm.get("d")), default="")}


def wjc_update(year, follow, old_wjc, manual):
    """The World Juniors block for data.json."""
    season = wjc_season(year)
    url = WJC_BASE.format(season=season) + "schedule"
    mt = wjc_page_data(fetch_text(url, "wjc.schedule"), "dateGames")
    PROBE.setdefault("wjc.schedule", shape(mt))
    players = {p["key"]: p for p in follow.get("players", [])}
    want = {norm(p["name"]): k for k, p in players.items()}
    old_games = {gm["id"]: gm for gm in (old_wjc or {}).get("games", [])}
    country = dict((old_wjc or {}).get("found") or {})  # found in lineups on earlier runs
    games = []
    for day in mt.get("dateGames", []):
        for x in day.get("games", []):
            o, gd = x.get("GameOverview") or {}, x.get("GameDetail") or {}
            when = o.get("startDateTime")
            d, t = to_bc(when) if when else (day.get("date"), None)
            gm = {"id": str(o.get("id")), "n": num(o.get("gameNumber")), "d": d, "t": t,
                  "round": o.get("round") or "", "home": wjc_team(o.get("home")), "away": wjc_team(o.get("away")),
                  "city": (o.get("venue") or "").split(",")[0].strip()}
            hs, vs = num((o.get("home") or {}).get("score")), num((o.get("away") or {}).get("score"))
            if (o.get("status") or "").lower() == "completed" and hs is not None and vs is not None:
                gm["final"] = True
                gm["home"]["score"], gm["away"]["score"] = hs, vs
                if o.get("shootout"):
                    gm["ot"] = "SO"
                elif o.get("overtime"):
                    gm["ot"] = "OT"
            lines, boxed = wjc_box_lines(gd, gm, want, country)
            if boxed:
                gm["box"] = True
            gm["lines"] = lines
            prev = old_games.get(gm["id"]) or {}
            if prev.get("scanned"):
                gm["scanned"] = True
            games.append(gm)
    games.sort(key=lambda gm: (gm["d"] or "", gm["t"] or "99", gm["n"] or 0))

    # lineups from single-game pages (games without a box score), each read once
    scans = 0
    for gm in games:
        if gm.get("final") and not gm.get("box") and not gm.get("scanned") and scans < WJC_SCANS:
            scans += 1
            try:
                country.update(wjc_lineups(year, gm["id"], want))
                gm["scanned"] = True
            except Exception as e:  # noqa: BLE001
                warn("World Juniors game %s: lineups not read (%s)" % (gm["n"], e))
    found = dict(country)
    for k, p in players.items():  # follow.json "wjc" country (set before games start) fills gaps
        if p.get("wjc") and k not in country:
            country[k] = str(p["wjc"]).upper()

    # stat lines from news reports (wjc_lines.json) for games without a box score
    missing = []
    for gm in games:
        for k, abbr in country.items():
            if abbr not in (gm["home"]["abbr"], gm["away"]["abbr"]) or k in gm["lines"]:
                continue
            if gm.get("box") and gm.get("final"):  # full box score without them: not dressed
                gm["lines"][k] = {"dnp": True}
                continue
            got = (manual.get(k) or {}).get(str(gm["n"]))
            if got:
                gm["lines"][k] = dict(got, via="news")
            elif gm.get("final"):
                missing.append({"player": k, "name": players[k]["name"], "game": gm["n"], "date": gm["d"],
                                "match": "%s vs %s" % (gm["away"]["name"], gm["home"]["name"])})
    names = {}
    for gm in games:
        for side in ("home", "away"):
            names[gm[side]["abbr"]] = gm[side]["name"]
    return {"year": year, "title": "%d IIHF World Junior Championship" % year, "url": url,
            "summary": WJC_BASE.format(season=season) + "game-summary/",
            "players": {k: dict({"country": c, "countryName": names.get(c, c)}, **wjc_away(games, c))
                        for k, c in country.items()},
            "found": found, "games": games, "groups": wjc_standings(games), "missing": missing}


# ---------- Calendar feeds (.ics) ----------
# One calendar file per tab, next to data.json, for subscribing in a phone's
# calendar (webcal). One event per game, 2.5 hours long (all day when there's
# no time yet), from 30 days ago to the end of the season. After a game the
# score goes in the title and the stat lines in the notes. Event ids (UID)
# stay the same from run to run, so a calendar app replaces events instead
# of adding copies. No alerts.
SITE = "https://timtruong495.github.io/prospect-watch/"
CALENDARS = (  # file, title, page tab, which players ("teams" = the followed teams, "all" = everything)
    ("canucks-prospects.ics", "Canucks prospects", "prospects", "canucks"),
    ("other-players.ics", "Other players", "others", "other"),
    ("teams.ics", "Vancouver teams", "teams", "teams"),
    ("all-games.ics", "All games", "", "all"),  # all three tabs in one, each game once
)
CAL_DAYS_BACK = 30
CAL_LENGTH = dt.timedelta(minutes=150)


def last_name(name):
    parts = name.split()
    while len(parts) > 1 and parts[-1].rstrip(".").lower() in ("jr", "sr", "ii", "iii", "iv"):
        parts.pop()
    return parts[-1] if parts else name


def team_labels(teams, follow):
    """Short team names for event titles: 'Petes', 'Canucks', 'Michigan State'."""
    out = {}
    for k, t in teams.items():
        if t.get("league") == "NCAA":
            slug = next(((p.get("ids") or {}).get("chnTeam") for p in follow.get("players", [])
                         if p.get("teamKey") == k and (p.get("ids") or {}).get("chnTeam")), None) \
                or CHN_TEAMS.get(norm(t["name"]))
            out[k] = slug.split("/")[0].replace("-", " ") if slug else t["name"]
        else:
            out[k] = t["name"].split()[-1]
    # two teams with the same nickname (Vancouver and Abbotsford Canucks): the NHL team keeps it,
    # the others go by their city
    for k, t in teams.items():
        if t.get("league") != "NHL" and list(out.values()).count(out[k]) > 1 and " " in t["name"]:
            out[k] = t["name"].rsplit(" ", 1)[0]
    return out


def score_txt(s):
    """'W 4–2 OT' for the team named first."""
    return "%s %s–%s%s" % (s.get("res", ""), s.get("f"), s.get("a"), " " + s["ot"] if s.get("ot") else "")


def line_txt(l):
    """A player's stat line for the event notes."""
    if l.get("dnp"):
        return "did not play" + (" (backup goalie)" if l.get("why") == "backup" else " (%s)" % l["why"] if l.get("why") else "")
    parts = []
    if l.get("sv") is not None or l.get("ga") is not None:
        sv, ga = l.get("sv"), l.get("ga")
        if sv is not None:
            parts.append("%s saves" % sv)
        if ga is not None:
            parts.append("%s GA" % ga)
        if sv is not None and ga is not None and sv + ga:
            parts.append(("%.3f" % (sv / (sv + ga))).lstrip("0") + " SV%")
        if l.get("dec"):
            parts.append({"W": "win", "L": "loss", "O": "OT loss", "OTL": "OT loss"}.get(l["dec"], l["dec"]))
    else:
        g_, a_ = l.get("g"), l.get("a")
        pts = l.get("pts") if l.get("pts") is not None else (g_ or 0) + (a_ or 0)
        parts.append("%s G, %s A, %s PTS" % (g_ or 0, a_ or 0, pts))
        if l.get("pm") is not None:
            parts.append("%s%s" % ("+" if l["pm"] > 0 else "", l["pm"]))
        if l.get("sog") is not None:
            parts.append("%s SOG" % l["sog"])
        if l.get("pim"):
            parts.append("%s PIM" % l["pim"])
    return ", ".join(parts) + (" (from news reports)" if l.get("via") else "")


def ics_text(s):
    return str(s).replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def ics_fold(line):
    """Split a line into 75-byte pieces (calendar file rule), never inside a character."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode("utf-8")) > (75 if not out else 74):
            out.append(cur)
            cur = ""
        cur += ch
    out.append(cur)
    return "\r\n ".join(out)


def ics_event(uid, stamp, d, t, title, notes, url=None, location=None):
    if t:
        start = dt.datetime.fromisoformat("%sT%s" % (d, t)).replace(tzinfo=BC).astimezone(dt.timezone.utc)
        when = ["DTSTART:" + start.strftime("%Y%m%dT%H%M%SZ"),
                "DTEND:" + (start + CAL_LENGTH).strftime("%Y%m%dT%H%M%SZ")]
    else:
        day = dt.date.fromisoformat(d)
        when = ["DTSTART;VALUE=DATE:" + day.strftime("%Y%m%d"),
                "DTEND;VALUE=DATE:" + (day + dt.timedelta(days=1)).strftime("%Y%m%d")]
    lines = ["BEGIN:VEVENT", "UID:" + uid, "DTSTAMP:" + stamp] + when + [
        "SUMMARY:" + ics_text(title), "DESCRIPTION:" + ics_text("\n".join(notes)), "TRANSP:TRANSPARENT"]
    if location:
        lines.append("LOCATION:" + ics_text(location))
    if url:
        lines.append("URL:" + url)
    return lines + ["END:VEVENT"]


def club_events(data, labels, which, tab, start, stamp, cal):
    """Events for the players' (or followed teams') club games."""
    teams, is_teams = data["teams"], which == "teams"
    page = SITE + ("#" + tab if tab else "")
    plist = [p for p in data["players"] if which == "all" or (p.get("list") or "canucks") == which] if not is_teams else []
    on_team = {}
    for p in plist:
        on_team.setdefault(p["team"], []).append(p)
    keys = set(on_team) | ({k for k, t in teams.items() if t.get("followed")} if which in ("teams", "all") else set())
    norm_label = {norm(labels[k]): k for k in keys}
    wjc = data.get("wjc") or {}
    away = {k: v["away"] for k, v in (wjc.get("players") or {}).items() if v.get("away")}
    first = min((gm["d"] for gm in wjc.get("games", []) if gm.get("d")), default="")

    def here(p, gm):  # False while he's away at the World Juniors (unless he did play)
        l = (gm.get("lines") or {}).get(p["id"])
        return not (first <= gm["d"] <= away.get(p["id"], "") and (not l or l.get("dnp")))

    groups = {}  # one entry per game, even when two followed teams play each other
    for gm in data["games"]:
        if gm["team"] not in keys or not gm.get("d") or gm["d"] < start:
            continue
        lg = (teams.get(gm["team"]) or {}).get("league", "")
        if lg == "NCAA":  # college game ids change once the box score is up: match by day and schools
            other = norm_label.get(norm(gm.get("opp")))
            key = ("ncaa", gm["d"]) + tuple(sorted({gm["team"], other} - {None}))
        else:
            key = (lg.lower(), gm["gid"])
        groups.setdefault(key, []).append(gm)
    events, used = [], set()
    for key, gms in groups.items():
        main = next((gm for gm in gms if gm.get("home") is False), gms[0])
        ts = [main["team"]] + [gm["team"] for gm in gms if gm["team"] != main["team"]]
        lg = (teams.get(main["team"]) or {}).get("league", "")
        title = "%s %s %s" % (labels[main["team"]], "@" if main.get("home") is False else "vs", main.get("opp"))
        if main.get("ex"):
            title += " (exhibition)"
        by_team = {gm["team"]: gm for gm in gms}
        names = [last_name(p["name"]) for k in ts for p in on_team.get(k, []) if here(p, by_team[k])]
        if not names and not any(k in keys and (is_teams or which == "all") and teams[k].get("followed") for k in ts):
            continue  # everyone followed on this team is away
        if names and not is_teams:
            title += " · " + ", ".join(names)
        notes = []
        if main.get("score"):
            s = main["score"]
            title = score_txt(s) + " · " + title
            notes.append("Final: %s %s, %s %s%s" % (labels[main["team"]], s["f"], main.get("opp"), s["a"],
                                                    " (%s)" % s["ot"] if s.get("ot") else ""))
        else:
            joiner = " at " if main.get("home") is False else " vs "
            notes.append(joiner.join(teams[k]["name"] for k in ts) + " · " + lg)
        for k in ts:
            for p in on_team.get(k, []) if not is_teams else [p for p in data["players"] if p["team"] == k]:
                l = (by_team[k].get("lines") or {}).get(p["id"])
                if not here(p, by_team[k]):
                    notes.append(p["name"] + ": at the World Juniors")
                elif by_team[k].get("score"):
                    notes.append("%s: %s" % (p["name"], line_txt(l) if l else "no stat line yet"))
                else:
                    notes.append(p["name"] + ("" if len(ts) == 1 else " (%s)" % labels[k]))
        if main.get("note"):
            notes.append(main["note"])
        box = next((gm.get("box") for gm in gms if gm.get("box")), None)
        if box:
            notes.append("Box score: " + box)
        notes.append("Prospect Watch: " + page)
        uid = "%s-%s" % (cal, "-".join(re.sub(r"[^a-z0-9]+", "", str(x).lower()) for x in key))
        n, base = 2, uid
        while uid in used:
            uid, n = "%s-%d" % (base, n), n + 1
        used.add(uid)
        events.append((main["d"], main.get("t") or "", ics_event(uid + "@prospect-watch", stamp, main["d"], main.get("t"),
                                                                 title, notes, box or page)))
    return events


def wjc_events(data, which, tab, start, stamp, cal):
    """World Juniors games with followed players from this list."""
    w = data.get("wjc") or {}
    plist = [p for p in data["players"] if (which == "all" or (p.get("list") or "canucks") == which)
             and p["id"] in (w.get("players") or {})]
    events = []
    for gm in w.get("games", []):
        if not gm.get("d") or gm["d"] < start:
            continue
        sides = {s: [p for p in plist if w["players"][p["id"]]["country"] == gm[s]["abbr"]] for s in ("home", "away")}
        if not sides["home"] and not sides["away"]:
            continue
        us = "away" if sides["away"] else "home"
        them = "home" if us == "away" else "away"
        title = "WJC: %s %s %s · %s" % (gm[us]["name"], "@" if us == "away" else "vs", gm[them]["name"],
                                        ", ".join(last_name(p["name"]) for p in sides[us] + sides[them]))
        rnd = gm.get("round") or ""
        notes = ["%d World Junior Championship%s" % (w.get("year", 0), " · " + rnd if rnd else "")]
        if gm.get("final"):
            f, a = gm[us]["score"], gm[them]["score"]
            title = score_txt({"res": "W" if f > a else "L", "f": f, "a": a, "ot": gm.get("ot")}) + " · " + title
            notes = ["Final: %s %s, %s %s%s" % (gm["away"]["name"], gm["away"]["score"], gm["home"]["name"],
                                                gm["home"]["score"], " (%s)" % gm["ot"] if gm.get("ot") else "")] + notes
        for p in sides[us] + sides[them]:
            l = (gm.get("lines") or {}).get(p["id"])
            if gm.get("final"):
                notes.append("%s: %s" % (p["name"], line_txt(l) if l else "stat line not in yet (added from news reports, usually within a day)"))
            else:
                notes.append("%s (%s)" % (p["name"], w["players"][p["id"]].get("countryName")))
        link = (w.get("summary") or "") + str(gm["id"]) if gm.get("final") and w.get("summary") else w.get("url")
        if gm.get("final") and link:
            notes.append("Game summary: " + link)
        notes.append("Prospect Watch: %s#wjc" % SITE)
        uid = "%s-wjc%s-%s@prospect-watch" % (cal, w.get("year", ""), re.sub(r"[^a-z0-9]+", "", str(gm["id"]).lower()))
        events.append((gm["d"], gm.get("t") or "", ics_event(uid, stamp, gm["d"], gm.get("t"), title, notes,
                                                             link or SITE + "#wjc", gm.get("city"))))
    return events


def write_calendars(data, follow, today):
    """Write one .ics file per tab (see CALENDARS)."""
    labels = team_labels(data["teams"], follow)
    start = (dt.date.fromisoformat(today) - dt.timedelta(days=CAL_DAYS_BACK)).isoformat()
    stamp = dt.datetime.fromisoformat(data["updatedAt"].replace("Z", "+00:00")).strftime("%Y%m%dT%H%M%SZ")
    for fname, title, tab, which in CALENDARS:
        cal = fname.split(".")[0]
        events = club_events(data, labels, which, tab, start, stamp, cal)
        if which != "teams":
            events += wjc_events(data, which, tab, start, stamp, cal)
        events.sort(key=lambda e: (e[0], e[1]))
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Prospect Watch//Calendar feed//EN", "CALSCALE:GREGORIAN",
                 "METHOD:PUBLISH", "X-WR-CALNAME:" + ics_text("%s · Prospect Watch" % title),
                 "X-WR-CALDESC:" + ics_text("Games from Prospect Watch (%s%s). Scores and stat lines are added after each game." % (SITE, "#" + tab if tab else "")),
                 "X-WR-TIMEZONE:America/Vancouver", "REFRESH-INTERVAL;VALUE=DURATION:PT1H", "X-PUBLISHED-TTL:PT1H"]
        for e in events:
            lines += e[2]
        lines.append("END:VCALENDAR")
        (ROOT / fname).write_text("\r\n".join(ics_fold(x) for x in lines) + "\r\n", encoding="utf-8", newline="")


def load(name, default):
    p = ROOT / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else default


def main():
    follow = load("follow.json", None)
    if not follow:
        sys.exit("follow.json is missing")
    if "--calendars" in sys.argv:  # only rebuild the calendar files from the current data.json (no downloads)
        write_calendars(load("data.json", None), follow, dt.datetime.now(BC).strftime("%Y-%m-%d"))
        print("Calendar files written")
        return
    old = load("data.json", {"teams": {}, "players": [], "games": []})
    notes = load("notes.json", {})
    ids = load("ids.json", {"seasons": {}, "teams": {}, "players": {}})
    season = follow.get("season", "2026-27")
    season8 = season.split("-")[0] + str(int(season.split("-")[0]) + 1)
    today = dt.datetime.now(BC).strftime("%Y-%m-%d")

    # every team we need: followed ones plus each player's team
    teams = {}
    for t in follow.get("teamsFollowed", []):
        teams[t["key"]] = {"name": t["name"], "league": t["league"], "short": t.get("short"), "followed": True,
                           "ids": t.get("ids", {})}
    for p in follow.get("players", []):
        teams.setdefault(p["teamKey"], {"name": p["team"], "league": p["league"],
                                        "short": (old["teams"].get(p["teamKey"]) or {}).get("short"), "ids": {}})

    old_games = {}
    for gm in old.get("games", []):
        old_games.setdefault(gm["team"], []).append(gm)
    old_players = {p["id"]: p for p in old.get("players", [])}

    games_by_team, ok_teams, tried = {}, set(), 0
    for key, t in teams.items():
        lg = t["league"]
        prev = old["teams"].get(key) or {}
        t["record"] = prev.get("record")
        slug = None
        if lg == "NCAA":
            slug = next(((p.get("ids") or {}).get("chnTeam") for p in follow.get("players", [])
                         if p["teamKey"] == key and (p.get("ids") or {}).get("chnTeam")), None) or CHN_TEAMS.get(norm(t["name"]))
            if not slug:
                warn("%s: no College Hockey News page known for this school" % t["name"])
        if (lg not in HT and lg != "NHL" and lg != "NCAA") or (lg == "NCAA" and not slug):
            games_by_team[key] = old_games.get(key, [])  # not supported: keep what we have
            continue
        tried += 1
        try:
            if lg == "NCAA":
                t["_chn"] = "%s/schedules/team/%s" % (CHN, slug)
                new = ncaa_games(slug)
            elif lg == "NHL":
                abbrev = t["ids"].get("nhlAbbrev") or t["short"]
                t["_abbrev"] = abbrev
                new = nhl_games(abbrev, season8)
            else:
                sid = ids["seasons"].get(lg + " " + season) or ht_season(lg, season)
                ids["seasons"][lg + " " + season] = sid
                tid = t["ids"].get("hockeytech") or ids["teams"].get(key)
                if not tid:
                    tid, code = ht_team_id(lg, sid, t["name"])
                    ids["teams"][key] = tid
                    t["short"] = t["short"] or code
                t["_sid"], t["_tid"] = sid, str(tid)
                new = ht_games(lg, sid, tid)
            if len(new) < len(old_games.get(key, [])) // 2:
                raise RuntimeError("only %d games read, expected about %d" % (len(new), len(old_games.get(key, []))))
            # carry over anything the feed doesn't give us (older stat lines, notes)
            prev_by_day = {gm["d"]: gm for gm in old_games.get(key, [])}
            for gm in new:
                gm["team"] = key
                o = prev_by_day.get(gm["d"]) or {}
                if o.get("lines"):
                    gm["lines"] = dict(o["lines"])
                if o.get("note") and not gm.get("note"):
                    gm["note"] = o["note"]
                if o.get("bxp"):
                    gm["bxp"] = o["bxp"]
                if o.get("box") and not gm.get("box"):
                    gm["box"] = o["box"]
            games_by_team[key] = new
            ok_teams.add(key)
        except Exception as e:  # noqa: BLE001
            warn("%s: schedule not updated (%s)" % (t["name"], e))
            games_by_team[key] = old_games.get(key, [])
        if t.get("followed") and key in ok_teams and lg != "NCAA":
            try:
                t["record"] = nhl_record(t["_abbrev"], today) if lg == "NHL" else ht_record(lg, t["_sid"], t["_tid"], today)
            except Exception as e:  # noqa: BLE001
                warn("%s: standings not updated (%s)" % (t["name"], e))

    if tried and not ok_teams:
        sys.exit("No feed could be read; data.json left unchanged.")

    # college box scores: one page per game covers every tracked player on that team
    budget = 80
    for key, t in teams.items():
        if t["league"] == "NCAA" and key in ok_teams:
            names = {norm(p["name"]): p["key"] for p in follow.get("players", []) if p["teamKey"] == key}
            budget -= ncaa_fill_lines(t["name"], games_by_team[key], names, budget)

    players = []
    for p in follow.get("players", []):
        key, t = p["key"], teams[p["teamKey"]]
        o = old_players.get(key, {})
        out = {"id": key, "name": p["name"], "pos": p.get("pos", ""), "team": p["teamKey"],
               "note": notes.get(key, o.get("note", "")), "tags": p.get("tags", []), "draft": p.get("draft"),
               "stats": o.get("stats")}
        if p.get("list") == "other":
            out["list"] = "other"
        if p.get("pinTeam"):
            out["pinTeam"] = True
        lg, goalie = t["league"], p.get("pos") == "G"
        if lg == "NCAA":
            tg = games_by_team[p["teamKey"]]
            played = [gm for gm in tg if gm.get("score") and not gm.get("ex")]
            if p["teamKey"] in ok_teams and played and all(key in gm.get("bxp", []) for gm in played):
                log = {gm["gid"]: gm["lines"][key] for gm in played
                       if key in gm.get("lines", {}) and not gm["lines"][key].get("dnp")}
                st = season_stats(log, tg, goalie, lg, t["name"], t["_chn"])
                if st:
                    st["src"] = "College Hockey News"
                    out["stats"] = st
        elif p["teamKey"] in ok_teams:
            try:
                if lg == "NHL":
                    pid = (p.get("ids") or {}).get("nhl") or ids["players"].get(key) or nhl_player_id(t["_abbrev"], p["name"])
                    log = nhl_gamelog(pid, season8, goalie) if pid else None
                    url = "https://www.nhl.com/player/%s" % pid
                else:
                    pid = (p.get("ids") or {}).get("hockeytech") or ids["players"].get(key) \
                        or ht_player_id(lg, t["_sid"], t["_tid"], p["name"])
                    log = ht_gamelog(lg, t["_sid"], pid, goalie) if pid else None
                    url = HT[lg]["player"].format(pid)
                if not pid:
                    warn("%s: not found on the %s roster" % (p["name"], t["name"]))
                else:
                    ids["players"][key] = str(pid)
                    tg = games_by_team[p["teamKey"]]
                    for gm in tg:
                        if not gm.get("score"):
                            continue
                        lines = gm.setdefault("lines", {})
                        if gm["gid"] in log:
                            lines[key] = log[gm["gid"]]
                        elif key not in lines and settled(gm):
                            lines[key] = {"dnp": True}
                    st = season_stats(log, tg, goalie, lg, t["name"], url)
                    if st:
                        out["stats"] = st
            except Exception as e:  # noqa: BLE001
                warn("%s: stats not updated (%s)" % (p["name"], e))
        players.append(out)

    games = [gm for key in teams for gm in games_by_team.get(key, [])]
    games.sort(key=lambda gm: (gm.get("d") or "", gm.get("t") or "99"))
    data = {"updated": today, "updatedAt": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "teams": {k: {kk: vv for kk, vv in t.items() if not kk.startswith("_") and kk != "ids" and vv is not None}
                      for k, t in teams.items()},
            "players": players, "games": games, "warnings": WARN}
    year = wjc_year(today)
    if year:
        try:
            data["wjc"] = wjc_update(year, follow, old.get("wjc"), load("wjc_lines.json", {}))
        except Exception as e:  # noqa: BLE001
            warn("World Juniors not updated (%s)" % e)
            if old.get("wjc"):
                data["wjc"] = old["wjc"]
    try:
        write_calendars(data, follow, today)
    except Exception as e:  # noqa: BLE001
        warn("Calendar files not updated (%s)" % e)
    (ROOT / "data.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (ROOT / "ids.json").write_text(json.dumps(ids, indent=1), encoding="utf-8")
    if "--probe" in sys.argv:
        (ROOT / "probe.json").write_text(json.dumps(PROBE, indent=1, ensure_ascii=False), encoding="utf-8")
    print("Updated %d of %d feed teams, %d players, %d games, %d warnings" % (len(ok_teams), tried, len(players), len(games), len(WARN)))


if __name__ == "__main__":
    main()
