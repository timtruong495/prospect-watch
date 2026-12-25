# Prospect Watch

Schedules, scores and stats for Vancouver Canucks prospects, other players worth following,
and the Canucks, Abbotsford Canucks and Vancouver Giants. Times are Vancouver time unless you
pick another time zone at the top of the page (Mountain, Central, Eastern, Atlantic, Newfoundland,
or "This device's time zone", which follows the phone when you travel). The choice is saved on
each device separately, so changing it on one phone doesn't change it for anyone else.

## How it works

- `index.html` is the page. It reads `data.json`.
- `update.py` runs on a schedule (see "What starts the updates" below), pulls the latest
  schedules, scores and stats from the NHL, AHL, OHL and WHL data feeds, and rewrites `data.json`.
- `follow.json` is the list of players and teams to follow. This is the only file you edit by hand.

College (NCAA) players have no data feed, so the script reads the College Hockey News schedule
and box-score pages instead. It knows Boston University, Michigan, Michigan State and Denver.
For a player at another school, add `"ids": {"chnTeam": "School-Name/NN"}` to the player, taken
from the school's schedule address on collegehockeynews.com (`/schedules/team/School-Name/NN`).

## Put it on your phone's home screen

On an iPhone, open the site in Safari, tap **Share**, then **Add to Home Screen**. It gets its own icon and
opens like an app. Its time zone and other choices are saved separately from Safari's.

## Calendar feeds

Each tab (Canucks prospects, Other players, Teams) has its own calendar file that phones can
subscribe to: `canucks-prospects.ics`, `other-players.ics` and `teams.ics`. There's also
`all-games.ics`, which has every game from all three tabs, each one once. Use it instead of the
others if you follow more than one tab, so games on two tabs (like Cootes's Abbotsford games)
don't show up twice. `update.py` rewrites
them at every update, next to `data.json`. Each game is one event, 2.5 hours long (all day when
there's no start time yet). After a game the score goes in the title and stat lines in the notes.
They cover the last 30 days and the rest of the season, plus World Juniors games with your
players. While a player is away at the World Juniors, his club's games leave out his name. The "Subscribe in your calendar" link at the bottom of each tab has the iPhone and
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

## What starts the updates

- **Cloudflare is the main timer** (`timer/index.js`). It tells GitHub to run "Update data" every 20
  minutes from 4 PM to 1 AM Vancouver time, starting at 1 PM on weekends and during the World Juniors.
  The rest of the day it's once an hour, with a break from 1 to 5 AM. In July and August it's once a day.
- **GitHub's own schedule is the backup** (`.github/workflows/update.yml`). It often runs hours late.

### Set up the Cloudflare timer (once)

1. **Add the project to Cloudflare.** On dash.cloudflare.com, open **Workers & Pages**, click **Create
   application**, then **GitHub** (it may say **Import a repository**), and pick `prospect-watch`. If it
   isn't listed, follow the link there to give Cloudflare access to it. Leave every setting as it is and
   click **Save and Deploy**. It gets no web address: that's normal for a timer. Then check on
   [GitHub](https://github.com/settings/installations) that **Cloudflare Workers and Pages > Configure >
   Repository access** lists `prospect-watch`. Without it, Cloudflare never hears about changes.
2. **Make a key on GitHub.** Open
   [this page](https://github.com/settings/personal-access-tokens/new?name=Prospect+Watch+timer&description=Lets+the+Cloudflare+timer+start+Update+data&target_name=timtruong495&expires_in=280&actions=write):
   the name, end date and permission are filled in. Under **Repository access**, choose **Only select
   repositories** and pick `prospect-watch`. Check that **Permissions** shows Actions as read and write.
   Click **Generate token** and copy the key: GitHub shows it only once.
3. **Give the key to the timer.** Back on Cloudflare, open the `prospect-watch` project, then
   **Settings > Variables and Secrets > Add**. Type: **Secret**. Name: `GITHUB_KEY`. Value: the key.
   Click **Deploy**.
4. **Stop needless rebuilds.** In **Settings > Build > Build watch paths**, replace the `*` under include
   with `timer/*` and `wrangler.jsonc`. Otherwise Cloudflare rebuilds the timer after every score update.

Never put the key in a file, a chat or an email. It only works for this project's updates.

If updates don't start at :05, :25 and :45, first check that `GITHUB_KEY` is still listed under **Variables and
Secrets**, with the type Secret.

### Renew the key (once a year)

The key ends after 280 days, so around the start of the next season. Then the timer stops and only the
backup is left. Repeat step 2, then in step 3 edit `GITHUB_KEY` and paste the new key.

## Run an update right now

Go to the Actions tab, choose "Update data", and click "Run workflow".
