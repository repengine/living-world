import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { once } from "node:events";
import { chromium } from "playwright";
const home = await mkdtemp(join(tmpdir(), "v4-test-"));
const server = spawn(
  ".venv/bin/python",
  [
    "-m",
    "uvicorn",
    "living_world.api:app",
    "--host",
    "127.0.0.1",
    "--port",
    "0",
  ],
  {
    cwd: "..",
    env: {
      ...process.env,
      LIVING_WORLD_HOME: home,
      PYTHONPATH: "src",
      PATH: join(home, "bin"),
    },
  },
);
let browser;
const serverErrors = [];
try {
  const url = await new Promise((resolve, reject) => {
    server.stderr.on("data", (d) => {
      const m = d.toString().match(/http:\/\/127\.0\.0\.1:\d+/);
      if (m) resolve(m[0]);
      else if (d.toString().includes("ERROR")) {
        serverErrors.push(d.toString());
        console.error(d.toString());
      }
    });
    server.on("exit", () => reject(new Error("server exited")));
  });
  browser = await chromium.launch();
  for (const [width, height, title] of [
    [1280, 880, "Veyra"],
    [390, 844, "Far Lantern"],
  ]) {
    const page = await browser.newPage({ viewport: { width, height } });
    page.setDefaultTimeout(5000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e));
    const progress = page.waitForEvent("websocket");
    await page.goto(url);
    assert.ok((await progress).url().endsWith("/api/v1/progress"));
    const button = (name) => page.getByRole("button", { name, exact: true });
    const snap = async (step) => {
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
      );
      if (process.env.SCREEN)
        await page.screenshot({
          path: join(process.env.SCREEN, width + "-" + step + ".png"),
        });
    };
    await button(title).click();
    await snap("start");
    await page.getByLabel("Your name").fill("Rowan");
    await button("Preview campaign →").click();
    await page
      .getByRole("button", { name: /Enter (Red Quay|Dock Nine)/ })
      .click();
    const input = page.getByLabel("Your turn");
    await input.waitFor();
    await snap("play");
    await page
      .getByLabel("Person", { exact: true })
      .selectOption(title === "Veyra" ? "Iria" : "Kit");
    await button("Dialogue").click();
    await input.fill("I promise to visit again.");
    await button("Send ↑").click();
    await page
      .getByText(/hold you to that/)
      .first()
      .waitFor();
    await button("Action").click();
    await input.fill("work");
    await input.press("Enter");
    await page.getByText(/finish a shift/).waitFor();
    await page.getByLabel("Notebook").selectOption("Journal");
    await page
      .getByText(/I promise to visit again/)
      .last()
      .waitFor();
    await page.getByLabel("Notebook").selectOption("Saves");
    await button("Bookmark this turn").click();
    await button("Turn 2").waitFor();
    await button("Turn 2").click();
    await page.locator(".atlas h2").first().waitFor();
    await page.getByLabel("Notebook").selectOption("World");
    await page.locator(".map").waitFor();
    await page.getByLabel("Notebook").selectOption("Mechanics");
    await input.fill("test Fighting");
    await input.press("Enter");
    await page.locator(".atlas summary").first().click();
    await page
      .locator(".atlas")
      .getByText(/resolved-by-engine/)
      .waitFor();
    await page
      .getByRole("button", { name: /Fighting .*resolved-by-engine/ })
      .waitFor();
    await page.getByLabel("Notebook").selectOption("Calendar");
    await button("Wait 1 month").click();
    await page
      .getByText(/You spend 1 month/)
      .first()
      .waitFor();
    await page.getByLabel("Notebook").selectOption("Saves");
    await button("Turn 2").click();
    await page.locator(".atlas h2").first().waitFor();
    assert.equal(await page.getByText(/You spend 1 month/).count(), 0);
    assert.deepEqual(serverErrors, []);
    assert.deepEqual(errors, []);
    await page.close();
    console.log(title, width, "passed");
  }
} finally {
  await browser?.close();
  if (server.exitCode === null) {
    server.kill();
    await once(server, "exit");
  }
  await rm(home, { recursive: true, force: true });
}
