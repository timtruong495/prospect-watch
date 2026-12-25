// The timer for Prospect Watch. It runs on Cloudflare, which wakes it at :05, :25 and :45 every hour
// (see wrangler.jsonc). When an update is due, it tells GitHub to run "Update data".
// To change how often the site updates, change isDue(): Cloudflare publishes this file again when it changes
// on the main branch. Setup: README.md, "What starts the updates".

const START_UPDATE =
  "https://api.github.com/repos/timtruong495/prospect-watch/actions/workflows/update.yml/dispatches";

export default {
  async scheduled(event, env) {
    if (!isDue(event.scheduledTime)) return;
    if (!env.GITHUB_KEY) throw new Error("GITHUB_KEY is missing: add it in Settings > Variables and Secrets");
    const reply = await fetch(START_UPDATE, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${env.GITHUB_KEY}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "prospect-watch-timer",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    if (!reply.ok) throw new Error(`GitHub didn't start the update (${reply.status}): ${await reply.text()}`);
    console.log("Update started");
  },
};

function isDue(time) {
  // Vancouver stays on UTC-7 all year, so shift the clock and read it as if it were UTC.
  const now = new Date(time - 7 * 60 * 60 * 1000);
  const month = now.getUTCMonth() + 1;
  const day = now.getUTCDate();
  const hour = now.getUTCHours();
  const onTheHour = now.getUTCMinutes() < 20;
  const weekend = now.getUTCDay() === 0 || now.getUTCDay() === 6;
  const worldJuniors = (month === 12 && day >= 26) || (month === 1 && day <= 5);

  if (month === 7 || month === 8) return hour === 5 && onTheHour; // no games: once a day
  if (hour >= 1 && hour < 5) return false; // nothing changes overnight
  // Every 20 minutes while games are ending: 4 PM to 1 AM, from 1 PM on weekends and at the World Juniors.
  const gamesEnding = hour < 1 || hour >= (weekend || worldJuniors ? 13 : 16);
  return gamesEnding || onTheHour; // otherwise once an hour
}
