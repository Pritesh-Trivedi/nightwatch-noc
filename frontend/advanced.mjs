import assert from "node:assert/strict";
import { chromium } from "playwright-core";
const base = "http://localhost:5173",
  only = process.argv[2];
async function get(path) {
  const response = await fetch(base + "/api/" + path);
  assert.ok(response.ok, path);
  return response.json();
}
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "chrome",
});
try {
  const p = await browser.newPage({ viewport: { width: 1366, height: 768 } });
  p.setDefaultTimeout(9000);
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  await p.goto(base);
  await p.waitForSelector(".matrix button");
  await p.addScriptTag({ path: "node_modules/axe-core/axe.min.js" });
  const click = (name) =>
    p.getByRole("button", { name, exact: true }).first().click();
  const select = async (name) => {
    await click(name);
    await p.waitForSelector('main[data-dataset="' + name.toLowerCase() + '"]');
  };
  const slider = p.locator("[type=range]");
  async function audit(name, selector) {
    for (const width of [1366, 390, 768, 1440]) {
      await p.setViewportSize({ width, height: width === 1366 ? 768 : 900 });
      await p
        .locator(selector)
        .first()
        .evaluate((el) => el.scrollIntoView({ block: "start" }));
      await p.waitForTimeout(150);
      assert.ok(
        await p.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        name + width,
      );
      assert.doesNotMatch(
        await p.locator(selector).first().innerText(),
        /NaN|Invalid Date|undefined/,
      );
      if (process.env.SHOTS)
        await p.screenshot({ path: "node_modules/" + name + width + ".png" });
      const issues = await p.evaluate(async () =>
        (
          await window.axe.run({ runOnly: ["wcag2a", "wcag2aa", "wcag21aa"] })
        ).violations.map((v) => [v.id, v.nodes[0].html.slice(0, 140)]),
      );
      assert.deepEqual(issues, [], name + width + JSON.stringify(issues));
    }
  }
  if (!only || only === "forensics") {
    await click("Incidents");
    for (const version of ["Baseline", "Revised"]) {
      await select(version);
      const events = await get("incidents?dataset=" + version.toLowerCase());
      const event = events.find(
        (e) =>
          e.classification ===
          (version === "Baseline" ? "planned" : "unplanned"),
      );
      await p
        .locator("tbody button")
        .filter({ hasText: event.incident_id })
        .first()
        .click();
      if (version === "Baseline")
        await p.route("**/forensics?*", (r) => r.fulfill({ status: 503 }), {
          times: 1,
        });
      await click("Incident Forensics");
      if (version === "Baseline") await click("Retry");
      await p.waitForSelector(".forensics");
      const result = await get(
        "incidents/" +
          event.incident_id +
          "/forensics?dataset=" +
          version.toLowerCase(),
      );
      assert.equal(await p.locator(".sector").count(), result.sectors.length);
      assert.equal(await p.locator(".phase").count(), result.sectors.length);
      const last = result.window.end_interval_exclusive - 1;
      await p
        .locator('[data-slot="' + last + '"]')
        .first()
        .click();
      assert.equal(await slider.inputValue(), String(last));
      assert.equal(
        await p.locator(".slot[aria-pressed=true]").count(),
        result.sectors.length,
      );
      if (event.maintenance_ticket)
        assert.ok(
          (await p.locator(".forensics").innerText()).includes(
            event.maintenance_ticket,
          ),
        );
      if (version === "Baseline") await audit("forensics", ".forensics");
      await p.locator(".sector button").first().click();
      await p.waitForSelector("dialog .chart");
      await p.keyboard.press("Escape");
    }
    console.log("Forensics passed");
  }
  if (!only || only === "lineage") {
    const first = (await get("cells"))[0].cell_id;
    const cases = (
      process.env.LINEAGE_CASES || first + ":0," + first + ":288"
    ).split(",");
    await click("Network Explorer");
    for (const version of ["Baseline", "Revised"]) {
      await select(version);
      for (const [j, entry] of cases.entries()) {
        const [id, n] = entry.split(":");
        await p.fill('[aria-label="Cell or site ID"]', id);
        await p.locator(".tile").first().click();
        if (!j)
          await p.route("**/lineage?*", (r) => r.fulfill({ status: 503 }), {
            times: 1,
          });
        await click("Data Lineage Inspector");
        if (!j) await click("Retry");
        await p.fill("#lineage-slot", n);
        await click("Go");
        const x = await get(
          "cells/" +
            id +
            "/lineage?interval=" +
            n +
            "&dataset=" +
            version.toLowerCase(),
        );
        await p.waitForSelector(".calculation");
        assert.equal(await slider.inputValue(), n);
        const text = await p.locator(".calculation").innerText();
        assert.ok(text.includes(x.explanation), entry);
        assert.ok(text.toLowerCase().includes(x.state));
        if (x.reading) assert.ok(text.includes(String(x.reading.ingest_seq)));
        if (x.calculated_traffic_bytes !== null)
          assert.ok(
            text.includes(x.calculated_traffic_bytes.toLocaleString("en-US")),
          );
        assert.ok(text.includes("Discarded duplicate records"));
        console.log(
          version,
          n,
          x.comparison.change_type,
          x.state,
          x.counter_reset ? "reset" : x.first_reading ? "first" : "",
        );
        if (!j && version === "Revised") {
          await audit("lineage", ".calculation");
          await click("Later");
          await p.waitForSelector(".calculation");
          assert.equal(await slider.inputValue(), String(+n + 1));
        }
        await p.keyboard.press("Escape");
        await p.waitForSelector("dialog", { state: "detached" });
      }
    }
    console.log("Lineage passed");
  }
  if (!only || only === "simulation") {
    await select("Baseline");
    const prior = await get("change-request");
    await click("Rule Simulator");
    const simulated = p.locator("#minimum");
    let scans = 0;
    p.on("request", (req) => {
      if (req.url().includes("simulations/incidents")) scans++;
    });
    await simulated.press("End");
    assert.equal(await simulated.inputValue(), "12");
    await simulated.press("Home");
    assert.equal(await simulated.inputValue(), "1");
    await simulated.press("ArrowRight");
    assert.equal(scans, 0);
    await p.route(
      "**/simulations/incidents?*",
      (r) => r.fulfill({ status: 503 }),
      { times: 1 },
    );
    await click("Run simulation");
    await p.locator(".simulator [role=alert]").waitFor();
    for (const [name, threshold] of [
      ["Baseline", 2],
      ["Revised", 3],
    ]) {
      await select(name);
      if (name === "Revised") {
        await simulated.press("Home");
        await simulated.press("ArrowRight");
        await simulated.press("ArrowRight");
      }
      assert.equal(await simulated.inputValue(), String(threshold));
      const response = p.waitForResponse(
        (r) => r.url().includes("simulations/incidents?"),
        { timeout: 35000 },
      );
      await click(name === "Baseline" ? "Retry" : "Run simulation");
      await p.getByText(/Scanning .*histories/).waitFor();
      const x = await (await response).json();
      const expected = prior[name.toLowerCase()];
      await p.waitForSelector(".sim-results");
      assert.equal(x.dataset, name.toLowerCase());
      assert.equal(x.official_min_intervals, threshold);
      assert.equal(x.planned_incidents, expected.planned_incidents);
      assert.equal(x.unplanned_incidents, expected.unplanned_incidents);
      assert.equal(
        await p.locator(".sim-events tbody tr").count(),
        x.total_incidents,
      );
      assert.deepEqual(
        await p.locator(".simulator .impact td.amber").allTextContents(),
        [x.planned_incidents, x.unplanned_incidents, x.total_incidents].map(
          String,
        ),
      );
      assert.equal(
        await p.locator(".lane").first().locator("button").count(),
        expected.unplanned_incidents,
      );
      console.log(
        name,
        threshold,
        x.planned_incidents,
        x.unplanned_incidents,
        x.elapsed_seconds,
      );
      if (name === "Revised") await audit("simulation", ".simulator");
      await p.locator(".sim-events tbody button").first().click();
      await p.locator(".sim-events td:nth-child(6) button").first().click();
      await p.waitForSelector("dialog .chart");
      await p.keyboard.press("Escape");
    }
    await simulated.press("ArrowRight");
    assert.equal(await p.locator(".sim-results").count(), 0);
    await click("Run simulation");
    await p.getByText(/Scanning .*histories/).waitFor();
    await select("Baseline");
    await p.waitForTimeout(700);
    assert.equal(await p.locator(".sim-results").count(), 0);
    await simulated.press("End");
    await click("Run simulation");
    await p.waitForSelector(".sim-results", { timeout: 35000 });
    const result = await get("change-request");
    assert.deepEqual(result.assessment_answers, prior.assessment_answers);
    for (const version of ["baseline", "revised"])
      assert.deepEqual(await get("summary?dataset=" + version), prior[version]);
    assert.equal(scans, 5);
    console.log("Simulation and isolation passed");
  }
  assert.deepEqual(errors, []);
} finally {
  await browser.close();
}
