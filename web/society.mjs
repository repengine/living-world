import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { once } from "node:events";
import { chromium } from "playwright";

const home = await mkdtemp(join(tmpdir(), "v4-society-"));
const opts = { cwd: "..", env: { ...process.env, PYTHONPATH: "src" } };
const living = process.argv.includes("--living");
const regional = living || process.argv.includes("--region");
const cli = [
  "-m",
  living ? "living_world.societies.living" : regional ? "living_world.societies.region" : "living_world.societies",
  "--home",
  home,
];
const python = ".venv/bin/python";
let server, browser;
try {
  for (const args of [["init"], ["run", "--until", regional ? "24" : "2"]])
    execFileSync(python, [...cli, ...args], opts);
  server = spawn(python, [...cli, "inspect", "--port", "0"], opts);
  const url = await new Promise((resolve, reject) => {
    server.stderr.on("data", (data) => {
      const found = data.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
      if (found) resolve(found[0]);
    });
    server.on("exit", () => reject(new Error("Inspector failed to start")));
  });
  browser = await chromium.launch();
  for (const width of [1280, 390]) {
    const page = await browser.newPage({ viewport: { width, height: 880 } });
    page.setDefaultTimeout(5000);
    await page.goto(url);
    const click = async (name) =>
      page.getByRole("link", { name, exact: true }).click();
    await click("Timeline");
    await page.locator("article a").first().click();
    await page
      .getByText(regional ? "Causes" : "Consequences", { exact: false })
      .first()
      .waitFor();
    if (regional) {
      await click("Settlements");
      await page
        .getByRole("heading", { name: "Alderwick", exact: true })
        .waitFor();
      await click("Decisions");
      await page
        .getByText(living ? "Keep my schedule" : "Keep today's routine", { exact: false })
        .first()
        .waitFor();
    }
    await click(regional ? "Viewpoint" : "Knowledge");
    await click("Ewan");
    assert.match(await page.locator("main").innerText(), /hands shake/);
    await click("Iona");
    assert.doesNotMatch(await page.locator("main").innerText(), /hands shake/);
    if(living) {
      await click("Economy");
      assert.match(await page.locator("main").innerText(),/grain/);
      await click("Relationships");
      assert.match(await page.locator("main").innerText(),/contact/);
    }
    await click("Usage");
    assert.match(await page.locator("main").innerText(), /attempts/);
    assert.equal(
      await page.evaluate(() => document.documentElement.scrollWidth),
      width,
    );
    await page.close();
    console.log(
      regional ? "Regional inspector" : "Society inspector",
      width,
      "passed",
    );
  }
} finally {
  await browser?.close();
  if (server && server.exitCode === null) {
    server.kill();
    await once(server, "exit");
  }
  await rm(home, { recursive: true, force: true });
}
