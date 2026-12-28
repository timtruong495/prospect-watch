# Prospect Watch

A hockey tracking site: https://timtruong495.github.io/prospect-watch/ (GitHub Pages, main branch).
All times are Vancouver time. British Columbia stays on UTC-7 all year from 2026: convert via UTC.

## Working with the owner
- The owner is new to GitHub. Give step-by-step instructions for GitHub web tasks, but NOT for running
  workflows (they know how: Actions tab, pick the workflow, "Run workflow").
- When they report a problem: explain the cause and suggest a fix, then wait for approval or comments
  before committing. Only skip the wait when they've already said exactly what to change.
- Small fixes go straight to main (after approval). Bigger changes go as a pull request for them to merge.
- Test page changes in a browser (Playwright, phone width, light and dark) before committing.
- Explain in plain language; avoid jargon.

## Tabs
- **Canucks prospects** and **Other players**: player cards (season stats, last-5 totals, season pts/game,
  draft line, tags, news note; "Out:" notes show in red), a league filter (from each player's team, not
  tags), a tag filter, and a day-by-day schedule. Finished games show how each player did in the row
  ("1G 2A", "no points", "didn't play"); tap a game for the full stat line.
- **Player pages** (`#p/<key>`, opened from any player card): World Juniors and season stats, game log, next
  games. Back returns to the same spot on the tab it was opened from.
- Every tab starts with a **Today box** (`todayHtml()`): today's games, or the next day with games, plus
  yesterday's results until today's first game starts. Filters don't change it.
- `phase()` decides a game's status: On now for 2 h 45 min after the start, then Score soon, and No score
  after 18 hours. The page also reloads its data as soon as someone comes back to it.
- While a player is at the World Juniors, his club's games aren't listed under his name (page and calendars);
  his tournament games are listed instead. update.py works out until when (`wjc_away()`, saved as "away" and
  "done" in data.json's wjc.players).
- Every tab has a time zone picker under the title: Vancouver (default), Mountain, Central, Eastern,
  Atlantic, Newfoundland, or the device's zone. Saved per device (prefs.tz in localStorage). Game days,
  "Today", "Next:" and "Last updated" follow it; data.json stays in Vancouver time.
- Each of these three tabs ends with "Subscribe in your calendar" (its .ics feed, iPhone and Google steps,
  then the All games calendar).
- **Teams**: Vancouver Canucks (NHL), Abbotsford Canucks (AHL), Vancouver Giants (WHL).
- **World Juniors** (only Dec 1 to Jan 12): whole tournament schedule, group standings, cards for followed
  players on national teams, Canucks prospects / Other players filter. Finished days are folded away.
  Regular cards link to it.

## Files
- `index.html`: the whole page (inline CSS and JS). Reads `data.json`.
- `follow.json`: players and teams to follow. The only file edited by hand (plus Claude tasks, below).
  Player fields: key, name, list (canucks/other), pos, league, team, teamKey, tags, draft, ids, pinTeam,
  wjc (IIHF code, e.g. "CZE", set when named to a World Juniors team).
- `notes.json`: one news note per player key (written by the news task).
- `wjc_lines.json`: World Juniors stat lines for games without Canada (written by the stat-lines tasks).
- `update.py`: pulls all data and rewrites `data.json` and `ids.json`. Python standard library only.
- `.github/workflows/update.yml`: the "Update data" job. Runs `update.py --probe` and commits as
  prospect-watch-bot. Main gets these commits all the time, so fetch and rebase before pushing.
- `timer/index.js` + `wrangler.jsonc`: the main timer, a small Cloudflare Worker on the owner's free
  account that starts `update.yml` through GitHub's API. Its hours are in `isDue()`. Cloudflare publishes
  changes to it once they're on main. Setup and key renewal: README.md, "What starts the updates". The key
  is the Cloudflare secret `GITHUB_KEY`: the owner makes it and pastes it there, never in chat.
- Backup timer: the schedule in `update.yml` (:07 past the hour, 5 PM to 1 AM plus 7 AM and 1 PM Vancouver
  time, and hourly at :37 for the World Juniors). GitHub often starts these hours late or skips them
  (NOTES.md, 2026-12-24).
- `canucks-prospects.ics`, `other-players.ics`, `teams.ics`: calendar feeds, one per tab, plus
  `all-games.ics` (all three in one, each game once, so games on two tabs don't show twice). Written by
  update.py (`update.py --calendars` rebuilds them from data.json without downloading).
- `icons/` and `manifest.webmanifest`: home-screen icon and app name, and the picture for shared links (the
  `og:` tags in `index.html`). Original art: never use team or league logos.
- `ids.json` (cached league ids), `probe.json` (raw feed shapes for debugging), `README.md` (owner-facing
  how-to), `NOTES.md` (detailed technical log: read it before changing data code).
- `__pycache__/update.cpython-313.pyc` is tracked by mistake: don't commit changes to it.

## Data sources (no Claude usage)
- NHL: api-web.nhle.com (schedule, standings, player game logs).
- AHL, OHL, WHL: HockeyTech feed lscluster.hockeytech.com with each league's public key (in update.py).
  2026-27 season ids: AHL 94, OHL 88, WHL 295.
- NCAA: College Hockey News pages (team schedule, each box score read once). Known schools:
  Boston-University/10, Michigan/31, Michigan-State/32, Denver/20; others need ids.chnTeam in follow.json.
  Exhibition games are shown but not counted. Ties show as T.
- World Juniors: Hockey Canada's tournament pages (built-in Next.js page data). They have every game and
  score, but player stats only for Canada's games (full box scores for both teams). Other games' stat
  lines come from wjc_lines.json. iihf.com, Elite Prospects and Flashscore were tested and ruled out:
  they refuse or don't allow automated access. Never work around a site's blocks or copy private headers.

## Claude sessions can't reach the data sites
This cloud environment's network blocks the hockey sites. To check a live source, add a temporary
probe script and a run-by-hand workflow that saves results to the repo, ask the owner to run it, then
read the results and delete the probe when done. Test code offline against saved samples.

## Scheduled Claude tasks (Sonnet, on the owner's account)
- "Prospect Watch news notes": Monday and Thursday 4:47 AM. Updates notes.json, moves players who change
  teams in follow.json, and from Dec 1 to Jan 12 sets "wjc" when national team rosters are announced.
  The owner created it in the routines form, so only they can edit it.
- "Prospect Watch WJC stat lines (Dec)" (Dec 26-31) and "(Jan)" (Jan 1-6), 4:47 AM: fill
  wjc_lines.json from data.json's wjc.missing list. Created by Claude; the owner attached the repository.
  Plain searches return last year's games, so their instructions name the 2027 tournament (cities, dates)
  and use extended search (NOTES.md, 2026-12-28). For a later tournament they switch to the year and cities
  in wjc.games, but update the year, cities and dates in their instructions before next December anyway.

## Ideas list
- Draft details still missing for Cootes, Rogowski, Malhotra, Dervin and Medvedev (a "draft" block in
  follow.json).
- Option to count exhibition games (Romani shows 10 points in 7 games without MSU's Oct 2 exhibition).
- Check the World Juniors tab on Dec 1, its first run against this year's live Hockey Canada page.
