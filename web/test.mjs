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
    await button("Custom").click();
    await page.locator(".hero #atlas-wash").waitFor({ state: "attached" });
    await snap("custom");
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
    const friend = title === "Veyra" ? "Iria" : "Kit";
    const notebook = page.getByLabel("Notebook");
    await notebook.selectOption("People");
    const person = page.locator(".atlas section").filter({
      has: page.getByRole("heading", { name: friend, exact: true }),
    });
    await person.getByRole("button", { name: "Honour promise" }).click();
    await page.locator(".log").getByText("You honour your promise").waitFor();
    await person.getByRole("button", { name: /Ask for 3/ }).click();
    await person.getByText("You owe " + friend).waitFor();
    await notebook.selectOption("Possessions");
    await page
      .locator(".atlas")
      .getByText("You owe " + friend)
      .waitFor();
    await button("Repay " + friend).click();
    await page.getByText("Nothing owed.").waitFor();
    await notebook.selectOption("People");
    await person.getByRole("button", { name: "Write" }).click();
    await input.fill("send Did you get home safely?");
    await input.press("Enter");
    await page.locator(".log").getByText("A courier takes").waitFor();
    await notebook.selectOption("Calendar");
    await button("Wait 1 week").click();
    await page
      .locator(".log")
      .getByText("A letter from " + friend)
      .waitFor();
    await notebook.selectOption("Correspondence");
    await page.locator(".atlas").getByText("Your letter reached me").waitFor();
    await snap("mail");
    const index = await (await page.request.get(url + "/api/v1")).json();
    const current = index.games.find((g) => g.title === title && g.rev === 7);
    assert.ok(current);
    const scope = "gallery:" + current.id + ":Rowan";
    await page.evaluate((key) => localStorage.setItem(key, "{corrupt"), scope);
    await notebook.selectOption("Gallery");
    const picker = page.getByLabel("Attach picture");
    await picker.setInputFiles({
      name: "bad.png",
      mimeType: "image/png",
      buffer: Buffer.from("not an image"),
    });
    await page.getByText(/could not be read/).waitFor();
    await picker.setInputFiles({
      name: "pixel.png",
      mimeType: "image/png",
      buffer: Buffer.from(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
        "base64",
      ),
    });
    await button("Remove").waitFor();
    await notebook.selectOption("Scene");
    await notebook.selectOption("Gallery");
    await page.locator("figure img").waitFor();
    await button("Remove").click();
    assert.equal(await page.locator("figure").count(), 0);
    const gameURL = url + "/api/v1/game/" + current.id;
    for (let revision = current.rev; revision < 46; revision++) {
      const response = await page.request.post(gameURL, {
        data: { key: "turn" + revision, revision, text: "look" },
      });
      assert.equal(response.status(), 200);
    }
    await page.reload();
    await page
      .getByRole("button", { name: new RegExp(title + ".*Turn 46") })
      .click();
    await notebook.selectOption("Chronicle");
    const log = page.locator(".log");
    assert.equal(await page.locator(".panel details").count(), 40);
    const offset = () => log.evaluate((el) => el.scrollHeight - el.scrollTop);
    const prior = await offset();
    await page.locator(".atlas").getByText("Read earlier turns").click();
    await page
      .locator(".panel")
      .getByText(/Arrival/)
      .first()
      .waitFor();
    assert.equal(await page.locator(".panel details").count(), 47);
    assert.ok(Math.abs(prior - (await offset())) < 3);
    assert.equal(await page.getByText("Read earlier turns").count(), 0);
    await notebook.selectOption("Calendar");
    await button("Set aside time").click();
    await input.fill("arrange 1 day for market visit");
    await input.press("Enter");
    const appointment = page.locator(".atlas").getByText(/^market visit · Day /);
    await appointment.waitFor();
    await notebook.selectOption("Household");
    assert.equal(await appointment.count(), 0);
    await notebook.selectOption("Calendar");
    await appointment.waitFor();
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
