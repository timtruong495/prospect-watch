# Prospect Watch

Schedules, scores and stats for Vancouver Canucks prospects, other players worth following,
and the Canucks, Abbotsford Canucks and Vancouver Giants. Times are Vancouver time unless you
pick another time zone at the top of the page (Mountain, Central, Eastern, Atlantic, Newfoundland,
or "This device's time zone", which follows the phone when you travel). The choice is saved on
each device separately, so changing it on one phone doesn't change it for anyone else.

## How it works

- `index.html` is the page. It reads `data.json`.
- `update.py` runs on a schedule (see `.github/workflows/update.yml`), pulls the latest
  schedules, scores and stats from the NHL, AHL, OHL and WHL data feeds, and rewrites `data.json`.
- `follow.json` is the list of players and teams to follow. This is the only file you edit by hand.

College (NCAA) players have no data feed, so the script reads the College Hockey News schedule
and box-score pages instead. It knows Boston University, Michigan, Michigan State and Denver.
For a player at another school, add `"ids": {"chnTeam": "School-Name/NN"}` to the player, taken
from the school's schedule address on collegehockeynews.com (`/schedules/team/School-Name/NN`).

## Calendar feeds

Each tab (Canucks prospects, Other players, Teams) has its own calendar file that phones can
subscribe to: `canucks-prospects.ics`, `other-players.ics` and `teams.ics`. There's also
`all-games.ics`, which has every game from all three tabs, each one once. Use it instead of the
others if you follow more than one tab, so games on two tabs (like Cootes's Abbotsford games)
don't show up twice. `update.py` rewrites
them at every update, next to `data.json`. Each game is one event, 2.5 hours long (all day when
there's no start time yet). After a game the score goes in the title and stat lines in the notes.
They cover the last 30 days and the rest of the season, plus World Juniors games with your
players. The "Subscribe in your calendar" link at the bottom of each tab has the iPhone and
Google Calendar steps. Players added to `follow.json` show up in the calendar at the next update.

## World Juniors (Dec 26 to Jan 5)

From Dec 1 to Jan 12 the page has a World Juniors tab: the whole tournament schedule, scores and
group standings, plus cards for any followed player on a national team. The data comes from Hockey
Canada's tournament pages. Hockey Canada only publishes player stats for Canada's games, so stat
lines for other games come from `wjc_lines.json`, which Claude's news task fills in from news reports.

Players are matched to their country from the game lineups. Before games start, you can set it by
adding `"wjc": "CZE"` to a player in `follow.json` (three-letter code: CAN, USA, SWE, FIN, CZE, SVK,
SUI, GER, LAT, NOR).

## Add or remove a player

Open `follow.json`, click the pencil icon, and copy an existing player block inside `"players"`.
Change these fields:

- `key`: any short unique id, for example `p-smith`
- `name`: the player's name as the league spells it
- `list`: `canucks` for a Canucks prospect, `other` for anyone else
- `pos`: C, LW, RW, D or G
- `league`: NHL, AHL, OHL, WHL or NCAA
- `team`: the full team name, for example `Kelowna Rockets`
- `teamKey`: a short id for the team, the same for every player on that team
- `tags`: optional labels, for example `["2027 draft"]`

Save with "Commit changes". The next scheduled update finds the player on the team's roster
and fills in the schedule and stats. To remove a player, delete their block.

## Run an update right now

Go to the Actions tab, choose "Update data", and click "Run workflow".
