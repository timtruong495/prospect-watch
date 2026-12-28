# Prospect Watch: move off Claude (working notes)

Live shared page (do not change its code or layout): https://claude.ai/artifact/N9SkU1raGztRLpsjgQtaUZ
This artifact is the private working copy. Its files are laid out like the future GitHub project.

## Files here
- index.html: copy of the live page (snapshot 2026-11-10), read-only, data still inline.
- follow.json: who/what is followed (players, teams, tags, draft info, league IDs). Hand-editable.
- PLAN.md: this file.
- (to come) update.py: script that writes data.json; data.json: what the page reads.

## Chunks
1. [done 2026-11-10] Daily refresh task no longer rechecks old games with missing stat lines.
2. [done 2026-11-10] Feeds confirmed with URLs the user pasted: NHL club-schedule-season works (season 20262027,
   regular season = gameType 2, started 2026-09-29; fields verified: id, gameType, startTimeUTC, gameState "OFF",
   homeTeam/awayTeam .abbrev .score .placeName.default, gameOutcome.lastPeriodType, gameCenterLink).
   HockeyTech keys valid: AHL regular season id 94, OHL 88, WHL 295 (path SiteKit.Seasons).
   Verified later the same night: NHL /standings/now (standings[].teamAbbrev.default, wins, losses, otLosses,
   points, gamesPlayed, divisionName, divisionSequence: all as the script expects).
   HockeyTech player gamebygame (OHL, Novotný id 9638, season 88): path SiteKit.Player.games, 17 rows; game id
   field is "id" (not game_id); fields goals, assists, points, plus_minus, penalty_minutes ("0.00"), shots,
   shots_on, date_played, home_team, visiting_team, player_team (Petes team id = 6). Script handles all of these.
   Open question: "shots" (7) vs "shots_on" (3) for shots on goal; script uses "shots".
   NOT yet verified: HockeyTech teamsbyseason, schedule, roster, standings; NHL roster, game-log.
   The web fetch tool returned a stale seasons page for the teamsbyseason URL twice, so test it on GitHub. This session can only fetch URLs the user pastes, exactly as pasted.
3. [done 2026-11-10] Working copy created with follow.json.
4. [draft saved 2026-11-10] update.py written; logic tested offline against stand-in feeds only. It finds
   records by key names at any depth (find_dicts), so nesting differences don't matter, but field names for the
   unverified endpoints are from memory. First real run: `python update.py --probe`, then read probe.json and
   warnings in data.json and fix names. data.json here is the seed copied from the live page (2026-11-10).
   Files it writes: data.json (page data), ids.json (cached league ids), probe.json (with --probe).
   Optional notes.json {playerKey: note} overrides notes (this is where Claude's news notes will go).
5. [done 2026-11-10] index.html is now standalone: no Claude features, loads data.json (relative fetch, works on
   GitHub Pages and as an artifact), shows a stale-data warning after 2 days, tags with a tag filter, draft line,
   recent form (last 5 games with a stat line) and points per game, and lists script warnings in the footer.
   Checked in Chromium at phone and desktop width, light and dark: renders, no sideways scroll.
   data.json here = seed from the live page (2026-11-10) plus tags/draft from follow.json.
   github-workflow-update.yml is the scheduled job (goes to .github/workflows/update.yml in the repo).
6. NCAA (BU, Michigan, Michigan State, Denver): box-score page reader.
7. GitHub: account, repo, Pages, scheduled Action. Then cut Claude's task to news notes 1-2x a week.
Later: World Juniors (Dec 26 to Jan 5) games, calendar (.ics) feed.

## Decisions
- IDs are resolved by the script, not looked up by hand: fetch the team's roster for the season and match
  the player by name; cache the id back into follow.json. Team ids come from the league's team list by name.
- Player keys in follow.json equal the player ids in the live page data, so existing results carry over.
- Times stored as Vancouver local; BC stays on UTC-7 all year from 2026 (convert via UTC, subtract 7h).
- pinTeam: stay on this team through call-ups (Räty on the Marlies).

## Feed notes (from memory, UNTESTED)
NHL: https://api-web.nhle.com/v1/club-schedule-season/VAN/20262027 ; /v1/standings/now ;
     /v1/gamecenter/{gameId}/boxscore ; /v1/player/{id}/game-log/20262027/2
HockeyTech: https://lscluster.hockeytech.com/feed/?feed=modulekit&fmt=json&lang=en&client_code={ahl|ohl|whl}&key={key}
     &view=seasons | teamsbyseason&season_id= | schedule&team_id=&season_id= | roster&team_id=&season_id=
     | player&category=gamebygame&player_id=&season_id= | statviewtype&type=standings&season_id=
     game summary: feed=gc&tab=gamesummary&game_id=
     Keys are the public ones embedded in each league's own website; read them from the league site when testing.

## Known gaps in the live data (script should fill)
- Abbotsford, Petes, Generals, Giants results start mid-October, not opening night.
- About 40 played games lack a tracked player's stat line (mostly Michigan, Denver, Marlies).
- Draft year/round/pick missing for Cootes, Rogowski, Malhotra, Dervin, Medvedev; pick number for Romani, Celebrini.

## First real run (2026-11-10, GitHub Actions) 
- Green, 0 warnings. All six feed teams loaded from opening night; ids resolved by name
  (ABB 440, Marlies 335, Giants 223, Petes 6, Generals 4; Cootes 11363, Novotný 9638, Rogowski 9126,
  Medvedev 8983, Räty 8753). HockeyTech field names in update.py are confirmed working.
- Compared with the hand-checked data from the Claude-run page: no score differences on any game.
  "shots" is shots on goal (matches a box score). Game times now come from the feeds; a few differ from the
  old page by an hour (old ones were converted by hand).
- Bug found: division standing label. stat=conference standings rows are grouped by conference and their
  division/rank fields are not the team's division rank. Fixed by taking the division from teamsbyseason and
  ranking inside it (AHL by points percentage, junior by points).
- probe.json now keeps the first 3 rows of each list (the first standings row is a header).

## College players added (2026-11-11)
- update.py reads College Hockey News: /schedules/team/<School>/<id> for schedule and scores, and each
  /box/final/... page once per game for tracked players' lines (marker "bxp" on the game = players already read).
  Worked on the first real run: 4 schools, 38/35/35/37 games, all box scores parsed (38 skater rows).
- CHN times have no AM/PM (hours below 11 are treated as PM). Exhibition games "(ex)" are shown but not counted
  in season totals. Ties show as T.
- A footnote number can come before the result ("31 Sat 1 W 5 - 3 vs. North Dakota", a special-event game); it's
  dropped before reading the score (fixed 2026-11-14: that game had shown the score as its opponent).
- Totals match the hand-checked numbers except Romani: 7 GP 5-5-10 here vs 8 GP 12 pts before, because
  CHN lists MSU's Oct 2 game vs Boston College as an exhibition.
- User allowed small fixes to go straight to main (2026-11-11). Workflow can be started with
  gh api -X POST repos/timtruong495/prospect-watch/actions/workflows/414203236/dispatches -f ref=main

## World Juniors tab (2026-11-13)
- Source: Hockey Canada's tournament pages (Next.js built-in data, "__NEXT_DATA__"):
  /en-ca/team-canada/men/junior/<season>/world-championship/stats/schedule, where <season> is 2026-27 for the
  2027 tournament. modelTournament.dateGames[].games[] has GameOverview (id, gameNumber, round, status,
  home/away abbr name score, overtime, shootout, startDateTime with offset, venue "City, ST") and GameDetail.
- Hockey Canada only enters player stats for Canada's games. Those games have full box scores for both teams
  (homeSkaterStats/awaySkaterStats, GoalieStats, Scratches). Other games: score only. Its tournament player-stats
  list is built from Canada's games only (Novotný: 2 GP in 2026 instead of 7). The HockeyTech official game
  report is empty for non-Canada games too.
- Single-game pages (/stats/game-summary/<id>, gameData.GameDetail) list both lineups as "Scratches" for
  non-Canada games; update.py reads each finished game once (8 per run, "scanned") to find which country a
  followed player is on.
- Ruled out: iihf.com (403 to automated requests), Elite Prospects (403), Flashscore (page is a shell; the
  stats come from an internal feed; terms forbid automated use). Checked in 5 test runs, 2026-11-13.
- Missing lines: Claude's news task reads data.json wjc.missing and writes wjc_lines.json
  {playerKey: {gameNumber: {"g":1,"a":0} | {"sv":25,"ga":2} | {"dnp":true}}}. update.py marks them "via news".
- Country before games start: follow.json "wjc": "CZE" on a player (IIHF three-letter code). Lineups found in
  games take priority.
- The tab and the update run from Dec 1 to Jan 12 (wjc_year in update.py). Outside it, data.json has no "wjc".
- Group standings are worked out from preliminary-round games (3/2/1/0 points; ties by goal difference, then
  goals for, not the IIHF head-to-head rule). Groups are named after the city where they play.
- Tested against the 2026 tournament's real data (saved during the tests, then deleted).

## Calendar feeds (2026-11-14)
- update.py writes canucks-prospects.ics, other-players.ics and teams.ics (write_calendars, CALENDARS) right
  before data.json. A failure there is a warning, not a failed run. `update.py --calendars` rebuilds them
  from the current data.json without downloading (used for offline testing).
- One event per game, 2.5 hours, times in UTC (no time zone block needed); all-day when the game has no time.
  Window: 30 days back plus everything ahead in data.json. TRANSP:TRANSPARENT (games don't block "busy"), no alarms.
- Titles: "<team> @|vs <opp> · <last names>"; teams.ics uses just the matchup. Short team names: last word of
  the name ("Petes", "Marlies"), college schools from the College Hockey News page name ("Michigan State").
  Two teams with the same nickname: the NHL team keeps it, the other uses its city ("Abbotsford").
  After the game: "W 4–2 OT · ..." from the point of view of the team named first.
- Two followed teams playing each other become one event, named from the away team's side. HockeyTech and
  NHL games match by game id. College game ids change once the box score is up, so college games match by
  day plus opponent name = the other followed school's name.
- UIDs: "<calendar>-<league>-<game id>" (college: "<calendar>-ncaa-<date>-<team keys>"; World Juniors:
  "<calendar>-wjc<year>-<game id>"), so updates replace events. The calendar name is in the UID so the same
  game in two subscribed calendars doesn't clash.
- World Juniors events (player calendars only) come from data.json "wjc", which only exists Dec 1 to Jan 12,
  so they drop out of the calendars after Jan 12 even though they're within 30 days.
- all-games.ics (added 2026-11-14, owner's choice): every player plus the followed teams in one calendar, same
  merging, so a game on two tabs is one event (Abbotsford games with Cootes, Michigan games with Dervin and DuPont).
  Teams with no followed player keep the bare matchup title. Each calendar's UIDs start with its own name.
- Checked with the Python icalendar parser (lines folded at 75 bytes, commas/semicolons escaped).

## Time zone picker (2026-12-09)
- Asked for by the owner: someone travels to Eastern time over the holidays. A select under each tab's
  title (tzHtml, ZONES in index.html): Vancouver (default), Mountain, Central, Eastern, Atlantic,
  Newfoundland, "This device's time zone". Saved in prefs.tz (localStorage), so it's per device.
- data.json times stay Vancouver (UTC-7 all year). when(d, t) turns a game's Vancouver date and time into
  the chosen zone with Intl.DateTimeFormat; games with no time keep their date. Vancouver itself is never
  converted through the browser's America/Vancouver rules (a device's time zone data may predate BC's
  switch), so "This device's time zone" on a Vancouver device also uses fixed UTC-7.
- Schedules are re-sorted and grouped by the day in the chosen zone (byShownDay), so a late game can move
  to the next day. The date ranges (7 days, 30 days, Results) and "Today" use today in the chosen zone.
  isDone() still works in Vancouver time (same moment either way).
- Checked: with Vancouver chosen, every tab and range renders exactly as before (text compared with the old
  page). Calendar feeds need nothing: their times are UTC, so phones show them in their own zone.

## World Juniors rosters (2026-12-09)
- 2027 tournament: Edmonton and Red Deer, Dec 26 to Jan 5. Edmonton group CAN, CZE, LAT, NOR, SUI;
  Red Deer group FIN, GER, SVK, SWE, USA.
- Canada named its final 22 on Dec 7 (no selection camp this year): Cootes, Malhotra, Lin, DuPont; not
  Dervin. Norway's full roster (Nov 30): Aaram-Olsen. Set "wjc" in follow.json for these five.
- Still preliminary on Dec 9: Czechia (Novotny; camp from Dec 12) and USA (Rogowski, 29 players, camp
  Dec 15-17, final roster about Dec 24). Left unset: the news task adds "wjc" once final, and update.py
  also finds them in game lineups after their first game.
- The Monday Dec 7 news run was at 4:48 AM, before Canada's announcement, and its broad search missed
  Norway's roster, so no "wjc" had been set.
- 2026-12-24: added Lucian Bernat (Owen Sound, OHL; on Slovakia's final roster) to follow.json. Set Rogowski to
  "USA" by hand: the final US roster came out Dec 23, but the Dec 24 news run still had him as preliminary.

## Extra update runs for the World Juniors (2026-12-24)
- GitHub ran the update about 8 times a day until Dec 7, then 1 to 4 a day (11 planned). From Dec 17 to 24 the
  next planned time after each run started about 5 hours late (median), and the times in between were skipped.
  It's GitHub-wide, not this project: github.com/orgs/community/discussions/215049, 215300, 215438.
- Added 24 schedule lines to update.yml: every hour at :37, Dec 26 to Jan 6 (UTC dates, same every year).
  They're separate lines on purpose: in discussion 215049, five separate daily lines still got 65 of 72 planned
  runs, while an hourly schedule got about 11 of 128. Each line's two times are 12 hours apart, so a late run
  is less likely to swallow the next one.
- Not proven on this project yet: check the run list on Dec 26. If runs still come hours apart, the next options
  are a run that repeats the update for a few hours once GitHub starts it, or starting the workflow from
  outside GitHub. If the separate lines work, the year-round line can be split the same way.
- The old schedule comment said 4 PM to midnight plus 6 AM and noon. With BC on UTC-7 all year it's 5 PM to 1 AM
  plus 7 AM and 1 PM: descriptions corrected, times unchanged.

## Cloudflare timer (2026-12-24)
- Why: GitHub's schedule is unreliable (above), but runs started through its API begin within seconds (9 of 9
  since November, 2 to 7 s). So a Cloudflare cron trigger (free plan: 5 per account) calls workflow_dispatch on
  update.yml. The updates stay on GitHub: update.py is Python, and free Workers get 10 ms of CPU and 50 requests
  a run (an update makes 22 to 31, more after college game nights).
- Hours in isDue() come from this season's 637 followed games with a start time: 90% end between 4 PM and 1 AM
  Vancouver, 7% on weekends from 1 to 4 PM. That's 38 updates on a weekday, 44 on a weekend or World Juniors day
  and about 12,100 a year. Each adds about 9 KB to the repository (2.3 MB after 264).
- wrangler.jsonc is at the top level and named prospect-watch, like the repository, so importing the project on
  Cloudflare needs no settings. Build watch paths (timer/*, wrangler.jsonc) stop a rebuild after every update.
- The key is a fine-grained GitHub token: this repository only, Actions read and write, 280 days (an end date in
  October, not during the World Juniors). If it's missing or refused, the run shows as an error on Cloudflare.
- Tested: a year of wake-ups against a stand-in for GitHub, single runs in Miniflare 4 (version 5 changed its
  options), and `wrangler deploy --dry-run`. To check it's live: "Update data" runs with the event
  workflow_dispatch at :05, :25 and :45.

## Page improvements (2026-12-25)
- Asked for by the owner after a review at iPhone size: right "Next" games during the World Juniors, today first
  on the World Juniors tab, refresh on return, On now / Score soon instead of an early "Final", a Today box,
  stat lines in result rows, player pages, icon and link preview, Medvedev's goals-against average.
- Tapping a player card used to filter the schedule, three screens further down. It now opens the player's page,
  so prefs.sel and prefs.wsel are gone (old saved ones are ignored). Team cards still filter.
- Away from the club: 20 club games between Dec 26 and Jan 5 were listed under players at the tournament. Club
  games come back the day after a country loses its quarterfinal or plays its relegation or medal game.
- "Didn't play" for AHL, OHL, WHL and NHL is only saved 8 hours after the start, because a game log can come in
  after the final score. Until then the row says "stats soon".
- Goals-against average: goals against per 60 minutes, from the ice time in each game line.
- Tested with Playwright at 340, 402 and 1200 px, light and dark, on six simulated days from Dec 24 to Jan 8
  (invented scores), plus the whole of update.py offline with stand-in feeds.

## World Juniors stat-line searches (2026-12-28)
- The Dec 28 run of "WJC stat lines (Dec)" confirmed none of the six missing lines: every search result was
  about the 2026 tournament (St. Paul and Minneapolis, Dec 2025), which had the same dates and some of the same
  matchups (Sweden vs Slovakia on Dec 26 both years). The six lines were filled from a chat instead (9c1bc19).
- Checked from a chat: a standard-mode search ("2027 World Junior Championship Sweden Slovakia December 27 box
  score") returned only 2025-26 pages. An extended-mode search naming the 2027 tournament, both countries, the
  score and the date ("... Czechia Norway 8-3 December 26 Edmonton box score") returned this year's pages.
- IIHF game pages this year: www.iihf.com/tournaments/2027/iihf-world-junior-championship-2027/games/<game
  number>-<code>-<code>/box-score (game 1 is 1-cze-nor). WebFetch gets only an empty "Loading…" shell (the
  table is drawn by JavaScript), but extended search results include the table text, without its column
  headings: "Adam NOVOTNY | CZE | LW | 1 | 0 | 1 | 0 | 0 | 0 | -1 | 3 | ...". The first three numbers are
  goals, assists and points (he had 1 G, 0 A); the rest weren't identified, so only goals and assists were
  taken from it. update.py can't use these pages: iihf.com refuses automated requests (2026-11-13).
- Other sources with this year's lines: canucksarmy.com (daily Canucks prospects recaps), chl.ca "2027 World
  Juniors daily", nhl.com daily roundups, iihf.com news recaps.
- Both stat-lines tasks' instructions now: name the 2027 tournament (Edmonton and Red Deer, Dec 26 to Jan 5) and
  warn about last year's, use extended mode for every search, put the score and date in each query, check the
  source's score against data.json (score, city and "ot" from wjc.games by game number), take only goals and
  assists from an IIHF table without headings (points must equal their sum), accept "pm", "sog" and "pim"
  when a source labels them, about 8 searches. The page already shows SOG, +/- and PIM for these lines. If
  wjc.games has dates after January 2027, they use that tournament's year (its last game's) and its cities.
- First test: the Dec 29 run (game 9, USA vs Slovakia: Rogowski and Bernat).
