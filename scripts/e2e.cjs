// Browser walk-through against a running app. USE A THROWAWAY DATABASE: it creates fictional test records.
// Usage: node scripts/e2e.cjs http://127.0.0.1:8765 [screenshot-folder]   (needs the playwright package)
const { chromium } = require("playwright");
const assert = require("node:assert");

const base = process.argv[2] || "http://127.0.0.1:8765";
const shots = process.argv[3];

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 860 } });
  const problems = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("console", (m) => {
    // Failed requests are expected for the validation step; web fonts may be offline.
    if (m.type() === "error" && !m.text().startsWith("Failed to load resource")) problems.push(m.text());
  });
  const shot = async (name) => { if (shots) { await page.waitForTimeout(1400); await page.screenshot({ path: `${shots}/${name}.png` }); } };
  const step = (text) => console.log("ok -", text);
  const form = (name) => page.getByRole("form", { name, exact: true });
  const nav = (name) => page.locator(".side").getByRole("link", { name });

  await page.goto(base);
  await shot("01-signin");
  await page.getByRole("button", { name: "Create a new account" }).click();
  await page.getByLabel("Full name").fill("Test Scout");
  await page.getByLabel("Email").fill(`scout${Date.now()}@example.test`);
  await page.getByLabel("Password (10+ characters)").fill("test-password-123");
  await page.getByRole("button", { name: "Create account", exact: true }).click();
  await page.getByRole("heading", { name: "Overview" }).waitFor();
  assert((await page.evaluate(() => document.getAnimations().length)) > 0, "no animations running");
  step("register, overview animates");

  const run = String(Date.now()).slice(-6);
  await nav("Teams & Matches").click();
  const group = (name) => page.getByRole("group", { name, exact: true });
  await group("Country").getByRole("button", { name: "England" }).click();
  await group("League").getByRole("button", { name: /Premier League/ }).click();
  assert.strictEqual(await group("Teams").getByRole("button").count(), 20);
  await group("Teams").getByRole("button", { name: /Arsenal/ }).click();
  await group("Teams").getByRole("button", { name: /Chelsea/ }).click();
  await form("Match").getByLabel("Kick-off").fill("2026-09-12T19:00");
  await form("Match").getByRole("button", { name: "Add match" }).click();
  await page.locator(".list").getByText("Arsenal vs Chelsea").waitFor();
  await shot("02-matches");
  await group("Country").getByRole("button", { name: "Vietnam" }).click();
  await group("League").getByRole("button", { name: /V\.League 1/ }).click();
  assert.strictEqual(await group("Teams").getByRole("button").count(), 14);
  await shot("12-vietnam");
  step("country, league, teams, match without typing dates for seasons");

  await nav("Player Explorer").click();
  await page.getByRole("button", { name: "+ New player" }).click();
  const player = `Sample Player ${run}`;
  await page.getByLabel("Full name").fill(player);
  await page.getByLabel("Position").fill("Winger");
  await page.getByLabel("Height (cm)").fill("178");
  await page.getByRole("button", { name: "Save player" }).click();
  await page.getByRole("heading", { name: player }).waitFor();
  await page.getByLabel("Country", { exact: true }).selectOption("Vietnam");
  await page.getByLabel("League", { exact: true }).selectOption({ label: "V.League 1" });
  await page.getByLabel("Team", { exact: true }).selectOption({ label: "Hanoi FC" });
  await page.getByLabel("Shirt number", { exact: true }).fill("11");
  await page.getByRole("button", { name: "Add to squad" }).click();
  await page.locator(".list").getByText("#11").waitFor();
  await shot("03-player");
  if (process.env.E2E_PNG) {
    await page.getByLabel("Player photo").setInputFiles(process.env.E2E_PNG);
    await page.locator("img.avatar.big").waitFor();
    step("player photo uploaded and shown");
  }
  await page.getByRole("link", { name: "Scout this player" }).click();
  await page.waitForFunction(() => document.querySelector('select[aria-label="Player"]')?.value);
  await page.getByRole("button", { name: "Submit for review" }).click();
  await page.getByText("Add at least one statistic before submitting").waitFor();
  step("player created and added to squad");

  await nav("Scout Submission").click();
  await page.getByRole("link", { name: "+ New submission" }).click();
  await page.getByLabel("Find player").fill(player);
  await page.getByLabel("Player", { exact: true }).selectOption({ label: player });
  await page.getByLabel("Match").selectOption({ index: 1 });
  await page.getByLabel("Shots", { exact: true }).fill("1");
  await page.getByLabel("Goals", { exact: true }).fill("3");
  await page.getByLabel("Shots on target").fill("1");
  await page.getByRole("button", { name: "Submit for review" }).click();
  await page.getByText("Cannot exceed shots on target").waitFor();
  step("invalid statistics rejected on the field");
  await page.locator('input[type="file"]').setInputFiles({ name: "m.csv", mimeType: "text/csv", buffer: Buffer.from("minutes,goals,shots,shots_on_target\n90,1,4,2\n") });
  await page.waitForFunction(() => [...document.querySelectorAll("input")].some((i) => i.value === "90"));
  await page.getByRole("button", { name: "Save draft" }).click();
  await page.getByRole("heading", { name: player }).waitFor();
  await page.getByRole("button", { name: "Submit for review" }).click();
  await page.getByText("Submitted for review").waitFor();
  await page.locator(".badge.submitted").waitFor();
  await shot("04-submission");
  step("CSV import, draft, submit");
  if (process.env.E2E_XLSX) {
    await page.locator('input[type="file"]').setInputFiles(process.env.E2E_XLSX);
    await page.waitForFunction(() => document.querySelector('input[aria-label="Minutes played"]').value === "77");
    const map = page.getByRole("img", { name: "Shot and pass map" });
    const size = await map.boundingBox();
    await map.click({ position: { x: size.width * 0.9, y: size.height * 0.5 } });
    await page.getByRole("button", { name: "Pass completed" }).click();
    await map.click({ position: { x: size.width * 0.5, y: size.height * 0.3 } });
    await map.click({ position: { x: size.width * 0.7, y: size.height * 0.4 } });
    await page.getByText("1 shot(s), 1 pass(es)").waitFor();
    const saved = page.waitForResponse((r) => r.request().method() === "PUT");
    await page.getByRole("button", { name: "Save changes" }).click();
    assert.strictEqual((await saved).status(), 200);
    await shot("16-shotmap");
    step("Excel import, shot and passing map saved");
  }

  await page.reload();
  await page.locator(".badge.submitted").waitFor();
  assert.strictEqual(await page.getByLabel("Minutes played").inputValue(), process.env.E2E_XLSX ? "77" : "90");
  step("data persists after reload");

  await nav("Overview").click();
  await page.getByRole("heading", { name: "Recent submissions" }).waitFor();
  await shot("05-overview");

  const theme = () => page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--green").trim());
  const switcher = page.locator(".switch");
  await switcher.getByRole("button", { name: "Basketball" }).click();
  await page.getByRole("heading", { name: "Basketball hub" }).waitFor();
  assert.strictEqual(await theme(), "#f6902e");
  await shot("08-basketball");
  await nav("Player Explorer").click();
  await page.getByText("Your database is empty").waitFor();
  await page.getByRole("button", { name: "+ New player" }).click();
  await page.getByLabel("Full name").fill(`Sample Guard ${run}`);
  await page.getByRole("button", { name: "Save player" }).click();
  await page.locator('.hero[data-sport="basketball"]').waitFor();
  await shot("09-basketball-player");
  await nav("Scout Submission").click();
  await page.getByRole("link", { name: "+ New submission" }).click();
  await page.getByText("Rebounding", { exact: true }).waitFor();
  assert.strictEqual(await page.locator("fieldset input").count(), 16);
  await shot("10-basketball-form");
  await page.getByRole("group", { name: "Submission sport" }).getByRole("button", { name: "Football" }).click();
  await page.getByText("Discipline", { exact: true }).waitFor();
  assert.strictEqual(await page.locator("fieldset input").count(), 21);
  await switcher.getByRole("button", { name: "All", exact: true }).click();
  await nav("Overview").click();
  await page.locator(".hero").nth(1).waitFor();
  await shot("11-all-sports");
  await page.locator('button.hero[data-sport="football"]').click();
  await page.getByRole("heading", { name: "Football hub" }).waitFor();
  assert.strictEqual(await theme(), "#17b897");
  await switcher.getByRole("button", { name: "All", exact: true }).click();
  step("sport switch: theme, filtering, hubs and forms per sport");

  // First account on a fresh database is the admin, so it can approve.
  await nav("Scout Review").click();
  await page.getByRole("button", { name: new RegExp(player) }).click();
  await page.getByRole("button", { name: "Approve", exact: true }).click();
  await page.getByText("Approved: statistics are now verified").waitFor();
  await nav("Football").click();
  await page.getByRole("heading", { name: "Football players" }).waitFor();
  await page.getByRole("link", { name: new RegExp(player) }).click();
  await page.getByRole("heading", { name: "AI playing-style analysis" }).waitFor();
  await page.getByText("Goal threat").waitFor();
  await page.getByRole("heading", { name: "Upload a video of this player" }).waitFor();
  await shot("15-profile");
  await nav("Basketball").click();
  await page.getByRole("heading", { name: "Basketball players" }).waitFor();
  assert.strictEqual(await theme(), "#f6902e");
  await nav("Comparison").click();
  await nav("Settings").click();
  await page.getByRole("heading", { name: "Users and roles" }).waitFor();
  await switcher.getByRole("button", { name: "All", exact: true }).click();
  step("review and approve, sport sections, automatic report, settings");

  if (process.env.E2E_VIDEO) {
    // Detections come from backend/tests/fake_worker.py, not from YOLO.
    await nav("Football").click();
    await page.getByRole("link", { name: new RegExp(player) }).click();
    await page.locator('input[accept="video/*"]').setInputFiles(process.env.E2E_VIDEO);
    await page.getByText("Waiting for the AI worker").waitFor();
    require("node:child_process").execFileSync("python3", ["backend/tests/fake_worker.py"], { stdio: "inherit" });
    await page.getByRole("heading", { name: /Who is who/ }).waitFor();
    await page.evaluate(() => { document.querySelector("video").currentTime = 5; });
    const mapped = page.waitForResponse((r) => r.url().includes("/tracks/1/player"));
    await page.locator("rect.box").first().click(); // one tap assigns the player the video was uploaded for
    assert.strictEqual((await mapped).status(), 200);
    await page.getByText("Screen positions only").waitFor();
    await page.getByRole("button", { name: "Click 4 corners" }).click();
    await page.waitForTimeout(900);
    const area = page.getByLabel("Tracked players");
    const box = await area.boundingBox();
    for (const [x, y] of [[0.01, 0.01], [0.99, 0.01], [0.99, 0.99], [0.01, 0.99]])
      await area.click({ position: { x: box.width * x, y: box.height * y } });
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await page.getByText("Plays high up the pitch").first().waitFor();
    await page.evaluate(() => { document.querySelector("video").currentTime = 5; });
    await page.locator("rect.box").first().waitFor();
    if (shots) {
      await page.locator(".stage").scrollIntoViewIfNeeded(); await shot("13-tracking");
      await page.getByRole("heading", { name: "Playing style" }).scrollIntoViewIfNeeded(); await shot("14-style");
    }
    await nav("Player Explorer").click();
    await page.getByRole("link", { name: new RegExp(player) }).click();
    await page.getByRole("heading", { name: /Playing style/ }).waitFor();
    await page.getByText("Plays high up the pitch").first().waitFor();
    await switcher.getByRole("button", { name: "All", exact: true }).click();
    step("video upload, track mapping, calibration, heatmap and style (stand-in detector)");
  }

  await page.setViewportSize({ width: 390, height: 844 });
  for (const hash of ["", "players", "matches", "scout", "scout/new", "video", "football", "compare", "review", "settings"]) {
    await page.goto(`${base}/#/${hash}`);
    await page.locator("h1").waitFor();
    await page.waitForTimeout(700);
    const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
    assert(overflow <= 0, `horizontal overflow on #/${hash}: ${overflow}px`);
    if (hash === "") await shot("06-mobile-overview");
    if (hash === "scout/new") await shot("07-mobile-form");
  }
  step("mobile width has no horizontal overflow");

  assert.deepStrictEqual(problems, []);
  step("no script errors");
  await browser.close();
})().catch((e) => { console.error(e); process.exit(1); });
