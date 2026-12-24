// Two browser-only journeys. The operator and CLI verify outcomes after play.
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { once } from "node:events";
import { mkdir, mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { chromium } from "playwright";

const { values } = parseArgs({
  options: {
    "local-history": { type: "boolean" },
    quick: { type: "boolean" },
    line: { type: "string", default: "adapt-42" },
    "through-day": { type: "string" },
    resident: { type: "string" },
    prefix: { type: "string" },
    shots: { type: "string" },
    home: { type: "string" },
  },
});
const local = !!values["local-history"];
if (local) {
  assert.ok(
    values.resident && !values.quick,
    "Choose a resident from the finished history for full local play.",
  );
} else
  assert.ok(
    !values.home,
    "Offline controls always use a new temporary directory.",
  );
const parent = local ? values.line : "founding";
const prefix = values.prefix ?? (local ? "adapt-play" : "offline");
const root = local
  ? values.home
  : await mkdtemp(join(tmpdir(), "v4-community-"));
const opts = {
  cwd: fileURLToPath(new URL("../", import.meta.url)),
  env: { ...process.env, PYTHONPATH: "src" },
};
const python = ".venv/bin/python";
const args = [
  "-m",
  "living_world.research",
  ...(root ? ["--home", root] : []),
];
const run = (line, ...params) =>
  JSON.parse(
    execFileSync(python, [...args, "--line", line, ...params], {
      ...opts,
      maxBuffer: 16 * 1024 * 1024,
    }),
  );
const target = values.quick ? 6 : 100;
const stories = [
  ["visitor", "Kestrel", prefix + "-visitor"],
  ["resident", values.resident ?? "Bess", prefix + "-resident"],
];

async function visit(browser, line, op, use) {
  const proc = spawn(python, [...args, "--line", line, op, "--port", "0"], {
    ...opts,
    stdio: ["ignore", "ignore", "pipe"],
  });
  const errors = [];
  try {
    const url = await new Promise((resolve, reject) => {
      let log = "";
      proc.stderr.on("data", (buf) => {
        log = (log + buf).slice(-4000);
        const match = log.match(/http:\/\/127\.0\.0\.1:\d+/);
        if (match) resolve(match[0]);
        if (buf.toString().includes("Traceback")) console.error(log);
      });
      proc.on("error", reject);
      proc.on("exit", () => reject(new Error("Local server quit. " + log)));
    });
    const context = await browser.newContext();
    const page = await context.newPage();
    page.setDefaultTimeout(local ? 300000 : 15000);
    page.on("pageerror", (error) => errors.push(error.message));
    page.on("request", (req) => {
      if (new URL(req.url()).origin !== url) errors.push(req.url());
    });
    await page.goto(url);
    await use(page);
    assert.deepEqual(errors, []);
    await context.close();
  } finally {
    if (proc.exitCode === null && !proc.signalCode) {
      const done = once(proc, "exit");
      proc.kill();
      await done;
    }
  }
}
async function responsive(page, scene) {
  for (const width of [390, 1280]) {
    await page.setViewportSize({ width, height: 900 });
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      width,
      scene,
    );
    if (values.shots) {
      await mkdir(values.shots, { recursive: true });
      await page.screenshot({
        path: join(values.shots, scene + "-" + width + ".png"),
      });
    }
  }
}
const link = (page, name) =>
  page.getByRole("link", { name, exact: true }).click();
const read = (page) => page.locator("main").innerText();
const revision = async (page) =>
  Number(await page.locator('input[name="revision"]').first().inputValue());
async function submit(page, button, expected = 303) {
  const [res] = await Promise.all([
    page.waitForResponse((r) => r.request().method() === "POST"),
    page.waitForEvent("domcontentloaded"),
    button.click(),
  ]);
  assert.equal(
    res.status(),
    expected,
    await page
      .getByRole("alert")
      .allTextContents()
      .then((a) => a.join(" ")),
  );
}
async function journey(page, mode, name, line) {
  const visitor = mode === "visitor";
  const form = page
    .locator("form")
    .filter({ has: page.locator('input[value="' + mode + '"]') });
  const person = form.locator('[name="target"]');
  if (visitor) await person.fill(name);
  else await person.selectOption({ label: name });
  await form.locator('input[name="text"]').fill(line);
  await submit(page, form.getByRole("button"));
  assert.equal(await revision(page), 1);
  const caption = () => page.locator(".caption .kicker").textContent();
  const town = async () => (await caption()).split(" · ")[1];
  const home = await town();
  const destination = home === "Greyhaven" ? "Alderwick" : "Greyhaven";
  const options = async () => {
    const more = page.locator("details.more-actions:not([open]) > summary");
    if (await more.count()) await more.click();
    return page.locator("[data-act]:visible")
      .evaluateAll((items) => items.map((x) => x.dataset.act));
  };
  const neighbors = async () =>
    (await page.locator("#recipient option").allTextContents()).slice(1);
  const neighborsAtHome = await neighbors();
  const friend = neighborsAtHome[0];
  assert.ok(friend, "The starting place has no interlocutor.");
  assert.ok((await caption()).startsWith(name + " · "));
  await responsive(page, mode + "-arrival");
  await page.locator("[data-act]").first().click();
  assert.equal(await page.locator("#words").inputValue(), (await options())[0]);
  await page.locator("[data-person]").first().click();
  assert.equal(await page.getByLabel("Listener").inputValue(), friend);
  const voice = page.getByLabel("Voice", { exact: true });
  assert.equal(await voice.inputValue(), "private");
  await voice.selectOption("projected");
  assert.equal(await voice.inputValue(), "projected");
  await page.getByRole("button", { name: "What changed?" }).click();
  assert.equal(await page.getByLabel("Mode").inputValue(), "inquiry");
  assert.equal(await voice.isVisible(), false);
  assert.equal(await voice.inputValue(), "private");
  assert.equal(await page.locator("#words").inputValue(), "What changed?");
  const counts = {};
  let turns = 0;
  let extraWaits = 0;
  let localJourneys = 0;
  let supplies = 0;
  let freightChecks = 0;
  const readScene = async () => {
    const text = await read(page);
    assert.doesNotMatch(
      text,
      /Private research|llama\.cpp|community-choice-|hands shake hauling rope/,
    );
    assert.ok(
      !text.includes("You have died."),
      "The story ended at turn " + turns,
    );
    return text;
  };
  const write = async (kind, text, targetName = "", expected = 303) => {
    const prev = await revision(page);
    await page.getByLabel("Mode").selectOption(kind);
    if (await page.locator("#recipient select").isVisible())
      await page
        .getByLabel("Listener")
        .selectOption({ label: targetName || "Choose…" });
    await page.getByLabel("Your response").fill(text);
    await submit(
      page,
      page.getByRole("button", { name: "Continue", exact: true }),
      expected,
    );
    if (expected !== 303) {
      assert.equal(await revision(page), prev);
      assert.equal(await page.locator("#words").inputValue(), text);
      return;
    }
    turns++;
    counts[kind] = (counts[kind] ?? 0) + 1;
    const visible = await readScene();
    assert.ok((await revision(page)) > prev, kind + " " + text);
    if (kind === "say")
      assert.ok(
        visible.includes(targetName + " says"),
        "No visible reply from " + targetName,
      );
    if (local && turns % 10 === 0)
      console.log(
        line,
        turns,
        await page.locator(".caption p").last().textContent(),
      );
  };
  // A reply or warning may wake us in the middle of an agreed visit or shift.
  // Use the same visible time control as a player. Preserve explicit interruption.
  const finishCurrent = async () => {
    let attempts = 0;
    const occupied = (choices) =>
      choices.includes("interrupt") || (choices.length === 1 && choices[0] === "cancel");
    while (occupied(await options())) {
      assert.ok(attempts++ < 8, "The current activity has not finished.");
      await wait("until free");
      extraWaits++;
    }
  };
  const act = async (text) => {
    if (!["interrupt", "cancel"].includes(text)) await finishCurrent();
    return write("action", text);
  };
  const seekWork = async (skill, attempt = "work " + skill) => {
    await finishCurrent();
    await write("action", attempt, "", 409);
    assert.match(await readScene(), /local access/);
    await act("travel for work private " + skill);
    assert.match(await readScene(), /at the Square/);
  };
  const returnToSquare = async () => {
    await act("walk to the Square");
    localJourneys++;
    assert.match(await readScene(), /at the Square/);
  };
  const ask = (text) => write("inquiry", text);
  const wait = (text) => write("wait", text);
  const order = (text) => write("order", text);
  const watch = (text) => write("watch", text);
  const direct = (text) => write("direction", text);
  const speak = (listener, text) => write("say", text, listener);
  const offered = async (pattern, fallback) =>
    act((await options()).find((x) => pattern.test(x)) ?? fallback);
  const rejoin = async (person) => {
    await finishCurrent();
    // A shift, a meal or a night's sleep can postpone the same meeting.
    for (let tries = 0; tries < 16 && !(await neighbors()).includes(person); tries++) {
      await wait("30 minutes");
      extraWaits++;
      await finishCurrent();
    }
    assert.ok((await neighbors()).includes(person), "Could not rejoin " + person);
  };
  const stock = async () => {
    await ask("What do I carry?");
    supplies++;
    const goods = await page.locator(".moment.own .prose").last().textContent();
    assert.match(goods, /coins/);
    return goods;
  };
  const makeTime = async (hours) => {
    await finishCurrent();
    const day = async () => (await page.locator(".caption p").last().textContent()).split(" · ")[0];
    for (let nights = 0; nights <= 3; nights++) {
      await ask("How is my health and how many hours of work are left?");
      supplies++;
      const health = await page.locator(".moment.own .prose").last().textContent();
      const remaining = health.match(/You have (\d+) hours of work left/);
      assert.ok(remaining);
      if (Number(remaining[1]) >= hours) return;
      assert.ok(nights < 3, "Still too tired after three nights of sleep");
      const today = await day();
      await act("sleep 8");
      extraWaits++;
      await finishCurrent();
      // Standing instructions or an interruption can stop a wait before midnight.
      for (let stops = 0; (await day()) === today; stops++) {
        assert.ok(stops < 8, "The day has not ended");
        await wait("until midnight");
        extraWaits++;
        await finishCurrent();
      }
    }
  };
  const cook = async (action) => {
    await makeTime(1);
    await act("buy 1 grain");
    const goods = await stock();
    assert.match(goods, /\b[1-9]\d* grain\b/);
    if (!/\b[1-9]\d* fuel\b/.test(goods)) {
      await makeTime(1);
      await act("buy 1 fuel");
      supplies++;
      assert.match(await stock(), /\b[1-9]\d* fuel\b/);
    }
    await makeTime(2);
    await act(action);
    assert.match(await readScene(), /spent 2 hours on hearth/);
  };
  const available = async (preferred, index = 0) => {
    await finishCurrent();
    const people = await neighbors();
    const other = people.includes(preferred)
      ? preferred
      : (people[index] ?? people[0]);
    assert.ok(other, "No one is within earshot on turn " + turns);
    return other;
  };
  // Keep a stale form open. Its rejected submission must leave the first turn intact.
  const oldTab = await page.context().newPage();
  await oldTab.goto(page.url());
  await oldTab.getByLabel("Your response").fill("walk to Hall");
  await ask(visitor ? "What do I carry?" : "What do I remember?");
  await submit(
    oldTab,
    oldTab.getByRole("button", { name: "Continue", exact: true }),
    409,
  );
  assert.match(await read(oldTab), /story has changed/);
  assert.equal(await revision(oldTab), 2);
  await oldTab.close();
  await direct(
    visitor
      ? "I intend to find work that will pay for a room"
      : "I intend to keep my household fed while the road is open",
  );
  await order("authorize meals and water");
  await act("walk to the Market");
  assert.ok(!(await neighbors()).includes(friend), "A listener followed without traveling.");
  await returnToSquare();
  assert.ok((await neighbors()).includes(friend), "No reunion after returning to the square.");
  await speak(
    friend,
    visitor
      ? "I just arrived. What kind of work do you do here?"
      : "How is work going for you this week?",
  );
  const answer = await page
    .locator(".moment.witness .prose")
    .last()
    .textContent();
  const followup = /food|eat|meal|hungry/i.test(answer)
    ? "I was thinking about supper too. Are you short of food?"
    : /rather not|private|myself/i.test(answer)
      ? "Fair enough. Is there a good place for a walk?"
      : visitor
        ? "Is there anything you could use a hand with?"
        : "Do you have enough supplies for the next few days?";
  await speak(friend, followup);
  await responsive(page, mode + "-conversation");
  await write("direction", "I owned this market last year.", "", 409);
  assert.match(await readScene(), /branching/i);
  if (!values.quick) {
    // A modest undertaking, one promise and a morning to check for a reply.
    await order("in 1 minute, work gather");
    const pendingRevision = await revision(page);
    await page.reload();
    assert.equal(await revision(page), pendingRevision);
    await link(page, "Notebook");
    assert.match(await read(page), /work gather/);
    await link(page, "Scene");
    await wait("1 minute");
    assert.ok((await options()).includes("interrupt"));
    await act("interrupt");
    await act("resume");
    let awaitingFreight = false;
    if (visitor) {
      await ask("How much grain can I order?");
      freightChecks++;
      awaitingFreight = (await readScene()).includes("freight route is full");
      if (awaitingFreight) {
        await write("action", "order 2 grain", "", 409);
        assert.match(await readScene(), /No room on the route/);
      } else {
        await act("order 2 grain");
      }
    } else {
      await rejoin(friend);
      await act("pledge 1 food " + friend);
    }
    await wait("until morning");

    await ask(visitor ? "Any deliveries due?" : "What did I promise?");
    await rejoin(friend);
    await offered(/^fulfill /, "visit " + friend);
    await speak(await available(friend), "How are you managing for meals?");
    await act("buy 2 food");
    await act(visitor ? "go to the Fields" : "walk to Mill");
    if (visitor) {
      await seekWork("gather");
    } else {
      await write("action", "buy 1 grain", "", 409);
      assert.match(await readScene(), /Visit the stalls/);
      await returnToSquare();
      await act("buy 1 grain then grind grain");
    }
    await ask("Which skills have I learned?");
    await act(
      "record I asked " + friend + " about work. Check back after the trip.",
    );
    await ask("How is the water supply?");

    // Household stores, a second neighbor and an offer of joint work.
    await ask("Who is in my family?");
    await ask("How much food do I have?");
    await act(visitor ? "sell 1 food" : "store 1 food");
    const second = await available(neighborsAtHome[1], 1);
    await speak(
      second,
      visitor
        ? "Would you rather work together or do you prefer to work alone?"
        : "What would make gathering food easier for you?",
    );
    await rejoin(second);
    await act("project gather " + second);
    await watch("shortage");
    await act("sleep 6");
    await wait("until morning");
    await offered(/^contribute /, "work gather");
    await ask("What do I still owe?");

    // Investigate a public record and plan a trip over the pass.
    await act("walk to the Hall");
    await returnToSquare();
    await act(home === "Greyhaven" ? "inspect lease" : "inspect pasture");
    await ask("What do I know from the records?");
    await rejoin(friend);
    await offered(visitor ? /^support / : /^oppose /, "visit " + friend);
    if (awaitingFreight) {
      await ask("How much grain can I order?");
      freightChecks++;
      assert.match(await readScene(), /Space for up to/);
      await act("order 2 grain");
    }
    await act(visitor ? "reserve suspend" : "order 2 grain");
    await ask(
      visitor ? "Who holds the market mandate?" : "Any deliveries due?",
    );
    await watch("clear");
    await direct("I intend to compare the cost of food in " + destination);
    if (!/\b[1-9]\d* pan\b/.test(await stock())) {
      await act("buy 1 pan");
      supplies++;
      assert.match(await stock(), /\b1 pan\b/);
    }
    // Sleeping is a separate activity. A wait alone can leave too little
    // labor to test the private shift on the far side of the pass.
    await act("sleep 6");
    supplies++;
    await wait("until morning");
    await act("travel " + destination);
    assert.equal(await town(), destination);
    await responsive(page, mode + "-across-the-pass");

    const away = await available("", 1);
    await ask("What prices are posted at this market?");
    await speak(
      away,
      visitor
        ? "Do you get enough work at this time of year?"
        : "Which food do you usually keep in reserve?",
    );
    const localAnswer = await page
      .locator(".moment.witness .prose")
      .last()
      .textContent();
    await speak(
      away,
      /grain|bread|ration|market/i.test(localAnswer)
        ? "Do you buy locally, or does it come over the pass?"
        : "What would make the road easier to use?",
    );
    await act(destination === "Greyhaven" ? "walk to Harbor" : "walk to Forge");
    if (destination === "Greyhaven") await seekWork("fish", "go fishing");
    else await seekWork("chop");
    await rejoin(away);
    await act("visit " + away);
    await cook("prepare a meal");
    await act("record I crossed the pass and spoke with " + away + ".");
    await wait("until morning");

    // Keep an ear open for business, follow up on evidence, offer real food.
    await act("walk to Hall");
    await returnToSquare();
    await act(
      destination === "Greyhaven" ? "inspect lease" : "inspect pasture",
    );
    await ask("What records do I know now?");
    await rejoin(away);
    await offered(/^support /, "visit " + away);
    await rejoin(away);
    await speak(away, "Is there anyone here you rely on?");
    await rejoin(away);
    await act("aid 1 food " + away);
    await act("walk to Inn");
    await act("rest 4");
    await watch("arrival");
    await wait("1 day");

    await watch("clear");
    await ask("What do I carry for the journey home?");
    await finishCurrent();
    // An authorized trip for provisions can already have brought us back.
    if ((await readScene()).includes("at the Square")) {
      await write("action", "walk to Square", "", 409);
      assert.match(await readScene(), /already at this destination/);
    } else {
      await returnToSquare();
    }
    await act("buy 1 food");
    await ask("How many coins are left?");
    await rejoin(away);
    await speak(
      away,
      "I plan to head back today. Do you have any news to share?",
    );
    await rejoin(away);
    await offered(/^(accept|answer) /, "visit " + away);
    await act(
      "record I want to compare what I heard with what I see on my return.",
    );
    await act("walk to Ford");
    await act("rest 1");
    await act("travel " + home);
    assert.equal(await town(), home);

    await rejoin(friend);
    const familiar = friend;
    await speak(
      familiar,
      visitor
        ? "What has kept you busy since I left?"
        : "How did the household fare while I was away?",
    );
    await ask("What changed since the trip?");
    await act("walk to Market");
    await ask("What prices are posted at the market today?");
    assert.match(await readScene(), /Visit the stalls at Square/);
    assert.match(await readScene(), /Last seen at Square · Year [0-9]+, day [0-9]+ · [0-9]+:[0-9]+/);
    await returnToSquare();
    await ask("What prices are posted at the market today?");
    supplies++;
    assert.match(await readScene(), /Current prices at Square/);
    assert.match(await readScene(), /food costs/);
    if (visitor) {
      await act("sell 1 food");
    } else {
      await ask("What can I take from the pantry?");
      supplies++;
      if ((await readScene()).includes("No portions are available")) {
        await write("action", "retrieve 1 food", "", 409);
        assert.match(await readScene(), /Insufficient food|No authority/);
        await act("buy 1 food");
      } else {
        await act("retrieve 1 food");
      }
    }
    await rejoin(familiar);
    await offered(/^fulfill |^contribute /, "visit " + familiar);
    await cook("work hearth");
    await ask("What can I do about grain?");
    await wait("until morning");

    // Change instructions, take back direct control and test practical choices.
    await order("revoke meals and water");
    await ask("What tools are mine?");
    await makeTime(2);
    await act("work gather");
    if (!(await options()).some((s) => s.startsWith("experiment "))) {
      await act("buy 1 wood");
      supplies++;
    }
    await makeTime(3);
    const trial = (await options()).find((s) => s.startsWith("experiment "));
    assert.ok(trial, "No familiar and supplied trial in the current situation");
    await act(trial);
    await ask("What have I learned?");
    await act("eat");
    await act(visitor ? "walk to the Wood" : "walk to the Market");
    if (visitor) {
      await ask("How is my health and how many hours of work are left?");
      supplies++;
      const remaining = (await readScene()).match(/You have (\d+) hours of work left/);
      assert.ok(remaining);
      // Without an axe we need five hours plus the walk back to the source.
      if (Number(remaining[1]) < 6) {
        await makeTime(6);
      }
      await seekWork("chop");
    } else await returnToSquare();
    if (!visitor) {
      await ask("How is my health and how many hours of work are left?");
      supplies++;
      if ((await readScene()).includes("You have 0 hours of work left")) {
        await write("action", "buy 1 food", "", 409);
        assert.match(await readScene(), /available working time/);
        await wait("until midnight");
        extraWaits++;
      }
      await act("buy 1 food");
    }
    await order("authorize routines");

    await direct(
      visitor
        ? "I intend to make a living from local work"
        : "I intend to keep enough in reserve for my family",
    );
    // A morning shift keeps its full duration after routines are authorized.
    await wait("until noon");
    await finishCurrent();
    await ask("What commitments are left?");
    await rejoin(familiar);
    await offered(/^(decline|refuse) /, "visit " + familiar);
    await speak(
      await available(familiar),
      visitor
        ? "What do you expect from the coming season?"
        : "What would you like to do when the chores are done?",
    );
    await rejoin(familiar);
    await act("gather " + familiar);
    await act(
      "record I came home to " + home + " after visiting " + destination + ".",
    );
    await watch("food");
    await wait("1 day");
    await ask("What do I remember?");
  }
  assert.equal(turns, target + extraWaits + localJourneys + supplies + freightChecks);
  await link(page, "Notebook");
  assert.match(await read(page), /Commitments/);
  if (!values.quick)
    assert.ok((await read(page)).includes("I crossed the pass"));
  await responsive(page, mode + "-notebook");
  await link(page, "Journal");
  if (!values.quick) {
    await page.getByRole("link", { name: /Older entries/ }).click();
    await page.getByRole("link", { name: /Newer entries/ }).click();
  }
  await link(page, "Branches");
  assert.match(await read(page), /Starting point/);
  await link(page, "Scene");
  assert.equal(await revision(page), turns + 1);
  return counts;
}

async function inspect(page) {
  for (const tab of [
    "Timeline",
    "People",
    "Economy",
    "Institutions",
    "Overview",
    "Usage",
  ]) {
    await link(page, tab);
    assert.match(await read(page), /Private research/i);
    if (tab === "Timeline") {
      await page.locator("article a").first().click();
      assert.match(await read(page), /Causes/);
    }
    if (tab === "People") assert.match(await read(page), /Viewpoint/);
    if (tab === "Usage") assert.match(await read(page), /input tokens/);
    await responsive(page, "research-" + tab);
  }
}

let browser;
let passed = false;
try {
  if (!local) {
    run(parent, "init");
    run(parent, "run", "--days", "1");
  }
  const before = run(parent, "report");
  assert.equal(before.mode, local ? "local" : "policy");
  assert.equal(
    before.day,
    local ? Number(values["through-day"] ?? 365 * 50) : 1,
  );
  assert.equal(before.player, "");
  assert.equal(before.pending, false);
  const lines = run(parent, "lines");
  for (const [mode, name, line] of stories) {
    assert.equal(before.living.includes(name), mode === "resident");
    assert.ok(
      !lines.includes(line),
      "Choose a fresh --prefix for both branches.",
    );
  }
  browser = await chromium.launch();
  for (const [mode, name, line] of stories) {
    const start = performance.now();
    let counts;
    await visit(browser, parent, "play", async (page) => {
      await responsive(page, "opening");
      counts = await journey(page, mode, name, line);
    });
    const result = run(line, "report");
    assert.equal(result.player, name);
    assert.equal(result.pending, false);
    assert.equal(result.revision, Object.values(counts).reduce((a, b) => a + b, 0) + 1);
    assert.ok(result.seconds > before.seconds);
    assert.ok(
      local ? result.usage.calls >= counts.say : result.usage.calls === 0,
    );
    assert.equal(run(line, "replay").verified, result.revision);
    assert.equal(run(parent, "report").hash, before.hash);
    const events = run(
      line,
      "events",
      "--viewer",
      name,
      "--limit",
      "500",
    ).filter((e) => e.number > before.events);
    const witnessed = (kind) => events.filter((e) => e.kind === kind).length;
    assert.equal(witnessed("reply"), counts.say);
    let physicalChain;
    if (!values.quick) {
      const instruction = events.find(
        (e) => e.kind === "authorized" && e.actor === name,
      );
      const started = events.find(
        (e) => e.kind === "attempt" && e.causes.includes(instruction?.number),
      );
      assert.equal(started?.at, instruction?.at + 60);
      const interrupted = events.find(
        (e) => e.kind === "interruption" && e.causes.includes(started.number),
      );
      assert.ok(interrupted);
      const resumed = events.find(
        (e) => e.kind === "resumed" &&
          e.causes.includes(started.number) && e.causes.includes(interrupted.number),
      );
      assert.ok(resumed && resumed.at >= interrupted.at);
      const work = events.find(
        (e) => e.kind === "work" && e.causes.includes(resumed.number),
      );
      assert.ok(work && work.changes.food > 0 && work.changes.hours < 0);
      assert.equal(
        interrupted.at - started.at + work.at - resumed.at,
        -3600 * work.changes.hours,
      );
      physicalChain = {
        order: instruction.number,
        start: started.number,
        pause: interrupted.number,
        resume: resumed.number,
        completion: work.number,
        changes: work.changes,
      };
      assert.ok(
        events.some(
          (e) =>
            e.kind === "reply" &&
            e.actor !== name &&
            events.some(
              (s) => s.kind === "speech" && e.causes.includes(s.number),
            ),
        ),
      );
      const trial = events.find((e) => e.actor === name && e.kind === "trial");
      assert.equal(trial?.changes.hours, -3);
      assert.ok(Object.entries(trial.changes).some(([key, v]) => key !== "hours" && v === -1));
      assert.ok(witnessed("journey") >= 2);
      const [outbound, homeward] = events.filter(
        (event) => event.kind === "journey" && event.actor === name,
      );
      assert.ok(outbound && homeward);
      const awayShift = events.find(
        (event) =>
          event.actor === name && event.kind === "work" &&
          event.at > outbound.at && event.at < homeward.at &&
          (event.changes.wood > 0 || event.changes.fish > 0),
      );
      assert.ok(awayShift && awayShift.changes.hours < 0, "No productive shift across the pass");
      const cooking = events.filter(
        (event) =>
          event.actor === name && event.kind === "work" &&
          event.changes.hours === -2 && event.changes.food > 0 &&
          event.changes.fuel === -1 && event.text.includes("hearth"),
      );
      assert.ok(cooking.some((event) => event.at > outbound.at && event.at < homeward.at),
        "No meal produced on the visit");
      assert.ok(cooking.some((event) => event.at > homeward.at),
        "No meal produced on return");
      assert.ok(
        events.some(
          (e) => e.kind === "written" && e.text.includes("crossed the pass"),
        ),
      );
      assert.ok(
        events.some(
          (e) => e.kind === "written" && e.text.includes("came home"),
        ),
      );
    }
    console.log(
      JSON.stringify({
        line,
        name,
        parent,
        openingDay: before.day,
        openingHash: before.hash,
        physicalChain,
        hash: result.hash,
        revision: result.revision,
        turns: counts,
        elapsed: result.seconds - before.seconds,
        observed: events.length,
        blocked: witnessed("blocked"),
        replies: witnessed("reply"),
        distinctListeners: new Set(
          events.filter((e) => e.kind === "reply").map((e) => e.actor),
        ).size,
        uniqueReplies: new Set(
          events
            .filter((e) => e.kind === "reply")
            .map((e) => e.text.split("“").at(-1)),
        ).size,
        checks: events.filter((e) => e.check).length,
        witnessedKinds: Object.fromEntries(
          [...new Set(events.map((e) => e.kind))]
            .sort()
            .map((k) => [k, witnessed(k)]),
        ),
        usage: result.usage,
        wall: Math.round(performance.now() - start) / 1000,
      }),
    );
  }
  await visit(browser, stories[0][2], "inspect", inspect);
  passed = true;
} finally {
  await browser?.close();
  if (!local && passed) await rm(root, { recursive: true, force: true });
  if (!local && !passed) console.error("Offline failure retained at " + root);
}
