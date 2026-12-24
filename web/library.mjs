// Restore both player histories after a full process restart, including in-progress work.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const root = await mkdtemp(join(tmpdir(), "v4-library-"));
const browser = await chromium.launch();
const errors = [];
async function session(use) {
  const server = spawn(
    ".venv/bin/python",
    [
      "-m",
      "uvicorn",
      "living_world.browser.server:create",
      "--factory",
      "--host",
      "127.0.0.1",
      "--port",
      "0",
    ],
    {
      cwd: fileURLToPath(new URL("../", import.meta.url)),
      env: { ...process.env, PYTHONPATH: "src", LIVING_WORLD_HOME: root },
      stdio: ["ignore", "ignore", "pipe"],
    },
  );
  const page = await browser.newPage();
  page.setDefaultTimeout(12000);
  page.on("pageerror", (e) => errors.push(e.message));
  try {
    const url = await new Promise((resolve, reject) => {
      let log = "";
      server.stderr.on("data", (data) => {
        log = (log + data).slice(-4096);
        const addr = log.match(/http:\/\/127\.0\.0\.1:\d+/);
        if (addr) resolve(addr[0]);
        if (data.toString().includes("Traceback")) console.error(log);
      });
      server.on("error", reject);
      server.on("exit", () => reject(new Error(log)));
    });
    page.on("request", (req) => {
      if (new URL(req.url()).origin !== url) errors.push(req.url());
    });
    await page.goto(url);
    await use(page);
  } finally {
    await page.close();
    if (server.exitCode === null && !server.signalCode) {
      const closed = once(server, "exit");
      server.kill();
      await closed;
    }
  }
}
async function send(page, button) {
  const [res] = await Promise.all([
    page.waitForResponse((r) => r.request().method() === "POST"),
    page.waitForEvent("domcontentloaded"),
    button.click(),
  ]);
  assert.equal(res.status(), 303, await page.locator("main").innerText());
}
const link = (p, name) => p.getByRole("link", { name, exact: true }).click();
const press = (p, name) =>
  send(p, p.getByRole("button", { name, exact: true }));
const read = (p) => p.locator("main").innerText();
async function respond(p, mode, text) {
  await p.getByRole("combobox", { name: "Mode" }).selectOption(mode);
  await p.getByLabel("Your response").fill(text);
  await press(p, "Continue");
}
async function fit(p) {
  for (const width of [390, 1280]) {
    await p.setViewportSize({ width, height: 900 });
    assert.equal(
      await p.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
  }
}
const cases = [
  ["visitor", "Robin", "Harbor visit", "winter light"],
  ["resident", "Bess", "Shipyard life", "evening song"],
];
try {
  await session(async (p) => {
    await fit(p);
    await p.getByLabel("World title").fill("The first summer");
    await press(p, "Create world");
    await p.getByText("Let time pass before entering").click();
    await p.getByLabel("Days to advance").fill("33");
    await press(p, "Advance history");
    for (const [kind, name, label, note] of cases) {
      await p.getByText("Choose a different date").click();
      await p.getByLabel("Days since founding").fill("11");
      await p.getByRole("button", { name: "Preview date" }).click();
      const form = p
        .locator("form")
        .filter({ has: p.locator('input[value="' + kind + '"]') });
      if (kind === "visitor") await form.getByLabel("Your name").fill(name);
      else await form.getByLabel("Resident").selectOption(name);
      await form.getByLabel("New branch name").fill(label);
      await send(p, form.getByRole("button"));
      await fit(p);
      assert.match(await read(p), /day 12/);
      await respond(p, "watch", note);
      await respond(p, "order", "in 3 hours, work gather");
      await link(p, "Branches");
      await p.getByLabel("Remember this moment").fill(note);
      await send(p, p.getByRole("button", { name: /Bookmark revision/ }));
      await link(p, "Library");
      await link(p, "The first summer");
    }
  });
  await session(async (p) => {
    for (const [, name, label, note] of [...cases].reverse()) {
      await link(p, label);
      assert.ok(
        (await p.locator(".caption .kicker").textContent()).startsWith(
          name + " ·",
        ),
        await read(p),
      );
      await link(p, "Branches");
      assert.ok((await read(p)).includes(note), await read(p));
      await link(p, "Scene");
      await respond(p, "wait", "4 hours");
      await link(p, "Notebook");
      assert.ok((await read(p)).includes(note), await read(p));
      const other = cases.find((x) => x[1] !== name);
      assert.ok(!(await read(p)).includes(other[3]));
      await link(p, "Library");
    }
    await link(p, "The first summer");
    assert.match(await read(p), /day 34/);
    await link(p, "Library");
    await p.getByLabel("World title").fill("Along the ford");
    await p.getByLabel("Settlement layout").selectOption("districts");
    await press(p, "Create world");
    const visitor = p.locator("form").filter({
      has: p.locator('input[value="visitor"]'),
    });
    await visitor.getByLabel("Your name").fill("Vale");
    await visitor.getByLabel("New branch name").fill("Morning arrival");
    await send(p, visitor.getByRole("button"));
    assert.equal(await p.locator(".caption h1").textContent(), "Harbor");
    await respond(p, "action", "walk to Ford");
    assert.equal(await p.locator(".caption h1").textContent(), "Ford");
    await fit(p);
  });
  assert.deepEqual(errors, []);
  console.log("Two campaign branches restored across a server restart.");
} finally {
  await browser.close();
  await rm(root, { recursive: true, force: true });
}
