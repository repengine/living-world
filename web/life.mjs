// Default runs create disposable engine controls. The optional mode uses only a finished local month.
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { once } from "node:events";
import { chromium } from "playwright";

const real = process.argv.includes("--local-month");
const folder = real ? undefined : await mkdtemp(join(tmpdir(), "v4-life-"));
const args = [
  "-m",
  "living_world.societies.life",
  ...(folder ? ["--home", folder] : []),
];
const opts = { cwd: "..", env: { ...process.env, PYTHONPATH: "src" } };
const python = ".venv/bin/python";
const run = (...params) =>
  JSON.parse(execFileSync(python, [...args, ...params], opts));
const parent = real ? "d-acceptance" : "village";
const branch = (name) => ["--line", name];
const prefix = real ? "d-play" : "offline";
if (!real) {
  run("init");
  run("run", "--days", "1");
}
const before = run(...branch(parent), "report");
assert.equal(before.seconds, 86400 * (real ? 30 : 1));
assert.equal(before.mode, real ? "local" : "engine");
const browser = await chromium.launch();
async function visit(line, op, callback) {
  const server = spawn(
    python,
    [...args, ...branch(line), op, "--port", "0"],
    opts,
  );
  try {
    const url = await new Promise((resolve, reject) => {
      server.stderr.on("data", (d) => {
        const m = d.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
        if (m) resolve(m[0]);
        if (d.toString().includes("Traceback")) console.error(d.toString());
      });
      server.on("exit", () => reject(new Error("Server exited")));
    });
    const page = await browser.newPage();
    page.setDefaultTimeout(real ? 300000 : 15000);
    await page.goto(url);
    await callback(page);
    await page.close();
  } finally {
    if (server.exitCode === null) {
      const exit = once(server, "exit");
      server.kill();
      await exit;
    }
  }
}
try {
  for (const [who, name, site] of [
    ["newcomer", "Kestrel", "Inn"],
    ["resident", "Bess", "Yard"],
  ]) {
    const line = prefix + "-" + who;
    const started = performance.now();
    run(...branch(parent), "enter", line, "--" + who, name);
    await visit(line, "play", async (page) => {
      const read = () => page.locator("main").innerText();
      assert.match(await read(), new RegExp(name));
      let turns = 0;
      const turn = async (kind, text, target = "") => {
        await page.getByLabel("Mode").selectOption({ label: kind });
        await page.getByLabel("Your words").fill(text);
        if (target)
          await page.getByLabel("Listener").selectOption({ label: target });
        const [res] = await Promise.all([
          page.waitForResponse((r) => r.request().method() === "POST"),
          page.getByRole("button", { name: "Continue" }).click(),
        ]);
        await page.waitForLoadState("domcontentloaded");
        assert.equal(
          res.status(),
          200,
          kind +
            " " +
            text +
            " " +
            (await page.getByRole("status").textContent()),
        );
        turns += 1;
        assert.doesNotMatch(
          await read(),
          /hands shake hauling rope|private-json|llama\.cpp|d-control/,
        );
        if (real)
          console.log(
            line,
            turns,
            kind,
            await page.locator("header small").innerText(),
          );
      };
      for (const width of [1280, 390]) {
        await page.setViewportSize({ width, height: 850 });
        assert.equal(
          await page.evaluate(() => document.documentElement.scrollWidth),
          width,
        );
      }
      await turn("Inquiry", "What do I carry?");
      await turn("Direction", "I intend to learn a trade here");
      await turn("Action", "sleep for 6 hours");
      await turn("Wait", "6");
      await turn("Action", "eat");
      await turn("Wait", "1");
      await turn(
        "Action",
        who === "resident"
          ? "walk to Yard"
          : "sketch the beams above the hearth",
      );
      await turn("Wait", "2");
      const others = (
        await page.locator('[name="target"] option').allTextContents()
      ).slice(1);
      assert(others.length > 0, await read());
      await turn(
        "Say",
        "What is the most difficult part of your work today?",
        others[0],
      );
      const journal = await page.locator(".journal").innerText();
      assert.ok(journal.includes(name + " to " + others[0]));
      await turn("Inquiry", "What do I remember?");
      await turn(
        "Action",
        "record return: I hope to come back before midnight",
      );
      await turn("Wait", "1");
      await turn("Action", "I enter a storytelling contest");
      await turn("Wait", "1");
      assert.match(await read(), /resolved-by-engine/);
      await turn("Action", "walk to Fair");
      await turn("Wait", "6");
      assert.match(await read(), /at Fair/);
      await turn("Action", "draw the stalls");
      await turn("Wait", "1");
      await turn("Action", "walk to " + site);
      await turn("Wait", "6");
      assert.match(await read(), new RegExp("at " + site));
      assert.equal(turns, 20);
    });
    const last = run(...branch(line), "report");
    assert.equal(last.seconds, before.seconds + 86400);
    assert.equal(
      last.usage.attempts,
      before.usage.attempts + last.branch_usage.attempts,
    );
    if (real) {
      assert.ok(last.branch_usage.attempts > 0);
      assert.equal(last.branch_usage.subscription_decisions, 0);
      console.log(JSON.stringify({
        line,
        wall: (performance.now() - started) / 1000,
        usage: last.branch_usage,
      }));
    }
    assert.equal(run(...branch(line), "replay").verified, last.revision);
    console.log(line, last.hash, last.revision);
  }
  const after = run(...branch(parent), "report");
  assert.equal(before.hash, after.hash);
  if (!real)
    await visit(parent, "inspect", async (page) => {
      for (const name of [
        "Timeline",
        "Viewpoint",
        "Skills",
        "Objects",
        "Economy",
        "Needs",
        "Beliefs",
        "Relationships",
        "Usage",
      ]) {
        await page.getByRole("link", { name, exact: true }).click();
        if (name === "Timeline") {
          await page.locator("article a").first().click();
          assert.match(await page.locator("main").innerText(), /Causes/);
        }
      }
      assert.match(await page.locator("main").innerText(), /attempts/);
    });
} finally {
  await browser.close();
  if (folder) await rm(folder, { recursive: true, force: true });
}
