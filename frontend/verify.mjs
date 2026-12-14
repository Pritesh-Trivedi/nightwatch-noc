import assert from "node:assert/strict";
import { chromium } from "playwright-core";
const base = "http://localhost:5173";
async function get(path) {
  const r = await fetch(base + "/api/" + path);
  assert.equal(r.status, 200);
  return r.json();
}
const report = await get("change-request");
const [revised, revisedInc, revisedTimeline] = await Promise.all(
  ["summary", "incidents", "timeline"].map((x) => get(x + "?dataset=revised")),
);
assert.deepEqual(revised, report.revised);
assert.equal(
  revisedInc.filter((x) => x.classification === "unplanned").length,
  revised.unplanned_incidents,
);
console.log(
  "Unplanned baseline / revised",
  report.baseline.unplanned_incidents,
  revised.unplanned_incidents,
);
const [s, t, c, snap, inc, runs, d, h] = await Promise.all(
  [
    "summary",
    "timeline",
    "cells",
    "snapshot?interval=288",
    "incidents",
    "sleeping-cells",
    "diagnostics",
    "health",
  ].map(get),
);
assert.equal(h.status, "ready");
assert.deepEqual(s, report.baseline);
assert.equal(revisedTimeline.length, t.length);
assert.equal(t.length, 576);
assert.equal(snap.cells.length, 480);
assert.equal(c.length, s.total_cells);
for (const [i, p] of t.entries()) {
  assert.equal(i, p.interval);
  assert.equal(
    Object.entries(p).reduce(
      (n, [k, v]) => (k.endsWith("_cells") ? n + v : n),
      0,
    ),
    c.length,
  );
}
for (const state of [
  "sleeping",
  "available",
  "down",
  "missing",
  "decommissioned",
])
  assert.equal(
    snap.cells.filter((x) => x.state === state).length,
    t[288][state + "_cells"],
  );
const ids = [...new Set(runs.map((x) => x.cell_id))].sort();
assert.equal(ids.length, s.sleeping_cells);
assert.equal(
  (await get("cells/" + ids[0] + "/history")).readings.length,
  t.length,
);
for (const k of ["planned", "unplanned"])
  assert.equal(
    inc.filter((x) => x.classification === k).length,
    s[k + "_incidents"],
  );
console.log(
  "API passed",
  ids.length,
  "cells",
  runs.length,
  "runs",
  inc.length,
  "incidents",
);
const browser = await chromium.launch({
  channel: process.env.BROWSER_CHANNEL || "chrome",
});
try {
  const p = await browser.newPage({
    viewport: { width: 1366, height: 768 },
    permissions: ["clipboard-read", "clipboard-write"],
  });
  p.setDefaultTimeout(5000);
  const errors = [];
  p.on("pageerror", (e) => {
    errors.push(e.message);
    console.error(e);
  });
  const click = (name) =>
    p.getByRole("button", { name, exact: true }).first().click();
  const count = async (sel, n) => {
    await p.waitForFunction(
      ([sel, n]) => document.querySelectorAll(sel).length === n,
      [sel, n],
    );
  };
  const slider = p.locator("[type=range]");
  const interval = async (n) =>
    p.waitForFunction(
      (n) => document.querySelector("[type=range]").value === String(n),
      n,
    );
  const check = async (name) => {
    await p.waitForTimeout(250);
    assert.equal(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
      true,
      name,
    );
    assert.doesNotMatch(
      await p.locator("body").innerText(),
      /NaN|undefined|Invalid Date/,
    );
    if (process.env.SHOTS)
      await p.screenshot({ path: "node_modules/" + name + ".png" });
    if (process.env.AUDIT) {
      const issues = await p.evaluate(async () =>
        (
          await window.axe.run({ runOnly: ["wcag2a", "wcag2aa", "wcag21aa"] })
        ).violations.map((v) => [
          v.id,
          v.nodes.length,
          v.nodes[0].html.slice(0, 120),
        ]),
      );
      console.log(name, issues);
      assert.deepEqual(issues, []);
    }
  };
  await p.goto(base);
  await count(".matrix button", 480);
  await p.addScriptTag({ path: "node_modules/axe-core/axe.min.js" });
  await check("overview");
  await click("Quick guide");
  await count(".guide dt", 6);
  await check("guide");
  await click("Dismiss guide");
  await count(".guide dt", 0);
  await click("Quick guide");
  await count(".guide dt", 6);
  await click("Quick guide");
  assert.ok(
    (await p.locator(".metrics").innerText()).includes(
      s.total_traffic_gb.toLocaleString("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      }),
    ),
  );
  await click("IST");
  await interval(288);
  assert.match(await p.locator(".stamp").innerText(), /05:30/);
  await click("UTC");
  await click("Start");
  await interval(0);
  await click("Next");
  await interval(1);
  await click("Previous");
  await interval(0);
  await p.selectOption('[aria-label="Playback speed"]', "8");
  await click("Play");
  await p.waitForFunction(
    () => +document.querySelector("[type=range]").value > 1,
  );
  await click("Pause");
  const paused = await slider.inputValue();
  await p.waitForTimeout(300);
  await interval(paused);
  await click("End");
  await interval(575);
  await click("Previous");
  await click("Play");
  await interval(575);
  await p.locator("[aria-label=Play]").waitFor();
  await slider.press("Home");
  await interval(0);
  await click("Day 2");
  await interval(288);
  await p
    .locator(".chart")
    .first()
    .click({ position: { x: 100, y: 80 } });
  assert.notEqual(await slider.inputValue(), "288");
  await p.setViewportSize({ width: 1440, height: 900 });
  await click("Network Explorer");
  await count(".tile", 480);
  await check("explorer");
  const columns = () =>
    p
      .locator(".clusters")
      .evaluate(
        (el) => getComputedStyle(el).gridTemplateColumns.split(" ").length,
      );
  const standard = await columns();
  await click("Compact");
  assert.ok((await columns()) > standard);
  await count(".compact .tile", 480);
  await check("compact");
  await click("Standard");
  await click("Compact");
  await click("Play");
  await p.waitForTimeout(600);
  await count(".tile", 480);
  await click("Pause");
  await p.fill('[aria-label="Cell or site ID"]', c[0].site_id);
  await count(".tile", 3);
  await p.selectOption("[aria-label=clusters]", c[0].cluster);
  await p.selectOption("[aria-label=vendors]", c[0].vendor);
  await p.selectOption("[aria-label=states]", "available");
  await click("Reset filters");
  await count(".tile", 480);
  await p.fill("form input", ids[0]);
  await p.locator("form input").press("Enter");
  await count(".tile", 1);
  await p.locator(".tile").focus();
  await p.locator("[role=tooltip]").waitFor();
  await p.keyboard.press("Enter");
  await count("dialog .chart", 4);
  await check("drawer");
  await p.keyboard.press("Escape");
  await count("dialog", 0);
  await p.locator(".lane button").first().click({ force: true });
  await p.locator(".detail").waitFor();
  await check("incidents");
  const table = p.locator(".investigation");
  await table.evaluate((el) => {
    el.scrollIntoView({ block: "start" });
    el.scrollTop = 170;
  });
  assert.ok(
    await table.evaluate(
      (el) =>
        el.scrollTop > 0 &&
        Math.abs(
          el.querySelector("thead").getBoundingClientRect().top -
            el.getBoundingClientRect().top,
        ) < 3 &&
        el.getBoundingClientRect().top >=
          document.querySelector(".replay").getBoundingClientRect().bottom,
    ),
  );
  await table.evaluate((el) => (el.scrollTop = 0));
  await p.selectOption("[aria-label=classifications]", "planned");
  await count("tbody tr", s.planned_incidents);
  await p.selectOption('[aria-label="Sort incidents"]', "Duration ↓");
  await p.locator("tbody button").first().click();
  await click("Inspect site");
  await count(".tile", 3);
  await click("← Back to Incidents");
  assert.equal(await p.inputValue("[aria-label=classifications]"), "planned");
  assert.equal(
    await p.inputValue('[aria-label="Sort incidents"]'),
    "Duration ↓",
  );
  await p.locator(".detail .filters button").first().click();
  await count("dialog", 1);
  await p.keyboard.press("Escape");
  await p.locator(".lane").last().locator("button").first().click();
  await count(
    ".run",
    runs.filter(
      (r) =>
        r.cell_id ===
        runs.slice().sort((a, b) => a.start_ts.localeCompare(b.start_ts))[0]
          .cell_id,
    ).length,
  );
  await click("Sleeping Cells");
  await count("tbody tr", ids.length);
  await click(ids.at(-1));
  await count(".run", runs.filter((r) => r.cell_id === ids.at(-1)).length);
  await click("Replay start");
  await check("sleepers");
  await click("Data & Diagnostics");
  await check("diagnostics");
  for (const b of d.benchmarks)
    assert.ok(
      (await p.locator("main").innerText()).includes(
        b.elapsed_seconds.toFixed(2),
      ),
    );
  const answers = [
    String(s.clean_readings),
    s.total_traffic_gb.toFixed(2),
    String(s.unplanned_incidents),
    s.mean_prb_pct.toFixed(2),
    ids.join(","),
  ];
  for (const [j, a] of answers.entries()) {
    await click("Copy A" + (j + 1));
    assert.equal(await p.evaluate(() => navigator.clipboard.readText()), a);
  }
  await p.setViewportSize({ width: 390, height: 844 });
  await click("Overview");
  await check("mobile");
  for (const width of [390, 768, 1366, 1440, 1920]) {
    await p.setViewportSize({ width, height: 900 });
    await p.waitForTimeout(240);
    const surface = p.locator(".plot-bounds").first();
    await surface.scrollIntoViewIfNeeded();
    const box = await surface.boundingBox();
    for (const ratio of [0.03, 0.5, 0.93]) {
      const x = Math.round(box.x + ratio * box.width);
      await p.mouse.click(x, Math.round(box.y + box.height / 2));
      await interval(Math.round(((x - box.x) * 575) / box.width));
    }
    await click("Change Impact");
    assert.match(
      await p.locator("main").innerText(),
      /Baseline and revised results/,
    );
    assert.equal(await p.locator("main button").count(), 2);
    assert.ok(
      (await p.locator("main").innerText()).includes(
        report.execution.elapsed_seconds.toFixed(2),
      ),
    );
    await check("impact" + width);
    await click("Overview");
  }
  await click("IST");

  await click("Day 2");
  await interval(288);
  let requested;
  await p.route("**/api/snapshot*", (r) => {
    requested = new URL(r.request().url()).searchParams.get("interval");
    return r.fulfill({ status: 503 });
  });
  await slider.press("PageUp");
  await p.locator("[role=alert]").waitFor();
  await p.unroute("**/api/snapshot*");
  await click("Retry connection");
  await count(".matrix button", 480);
  assert.ok(requested);
  await interval(requested);
  assert.match(await p.locator(".stamp").innerText(), /IST/);
  assert.equal(
    await p.locator('[aria-label="Playback speed"]').inputValue(),
    "8",
  );
  await click("Network Explorer");
  await count(".compact .tile", 480);
  await p.setViewportSize({ width: 1440, height: 900 });
  const switchTo = async (name) => {
    const title = await p.locator("h1").innerText();
    await click(name);
    await p
      .locator('main[data-dataset="' + name.toLowerCase() + '"]')
      .waitFor();
    assert.equal(await p.locator("h1").innerText(), title);
    assert.equal(
      await p.locator(".lane").first().locator("button").count(),
      (name === "Revised" ? revised : s).unplanned_incidents,
    );
    assert.match(await p.locator(".stamp").innerText(), /IST/);
  };
  const copyAnswers = async (codes) => {
    for (const code of codes) {
      await click("Copy " + code);
      assert.equal(
        await p.evaluate(() => navigator.clipboard.readText()),
        String(report.assessment_answers[code]),
      );
    }
  };
  const slot = t.findIndex(
    (row, j) => row.missing_cells > revisedTimeline[j].missing_cells,
  );
  assert.ok(slot >= 0);
  const [oldGrid, newGrid] = await Promise.all([
    get("snapshot?interval=" + slot),
    get("snapshot?interval=" + slot + "&dataset=revised"),
  ]);
  const changed = oldGrid.cells.find(
    (cell) =>
      cell.state === "missing" &&
      newGrid.cells.some(
        (other) => other.cell_id === cell.cell_id && other.state !== "missing",
      ),
  );
  const path = "cells/" + changed.cell_id + "/history";
  const [before, after] = await Promise.all([
    get(path),
    get(path + "?dataset=revised"),
  ]);
  await slider.evaluate((el, n) => {
    Object.getOwnPropertyDescriptor(
      HTMLInputElement.prototype,
      "value",
    ).set.call(el, n);
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }, slot);
  await interval(slot);
  for (const [name, history] of [
    ["Baseline", before],
    ["Revised", after],
    ["Baseline", before],
  ]) {
    await switchTo(name);
    await interval(slot);
    await count(".tile", 480);
    const tile = p
      .locator(".tile[aria-label^='" + changed.cell_id + "']")
      .first();
    const row = history.readings[slot];
    assert.ok((await tile.getAttribute("aria-label")).includes(row.state));
    await tile.click();
    await count("dialog .chart", 4);
    assert.ok(
      (await p.locator("dialog .metrics strong").first().innerText()).includes(
        row.traffic_gb == null ? "—" : row.traffic_gb.toFixed(5),
      ),
    );
    await p.keyboard.press("Escape");
  }
  await click("Overview");
  await switchTo("Revised");
  assert.ok(
    (await p.locator(".brief").innerText()).includes(
      revised.unplanned_incidents + " unplanned",
    ),
  );
  assert.ok(
    (await p.locator(".metrics").innerText()).includes(
      revised.total_traffic_gb.toLocaleString("en-US", {
        maximumFractionDigits: 2,
      }),
    ),
  );
  await check("revisedOverview");
  await click("Incidents");
  await count("tbody tr", revisedInc.length);
  await switchTo("Baseline");
  await count("tbody tr", inc.length);
  await switchTo("Revised");
  await count("tbody tr", revisedInc.length);
  await click("Sleeping Cells");
  await count(".chart", 1);
  await switchTo("Baseline");
  await count(".chart", 1);
  const historyRequest = p.waitForResponse((r) =>
    r.url().includes("/history?dataset=revised"),
  );
  await switchTo("Revised");
  await historyRequest;
  await count(".chart", 1);
  await click("Data & Diagnostics");
  await check("revisedDiagnostics");
  await copyAnswers(Object.keys(report.assessment_answers));
  await switchTo("Baseline");
  await copyAnswers(Object.keys(report.assessment_answers));
  await click("Change Impact");
  await switchTo("Revised");
  await copyAnswers(["A6", "A7"]);
  await check("finalImpact");
  await click("Overview");
  await click("Day 2");
  await click("Play");
  await switchTo("Baseline");
  await switchTo("Revised");
  await p.waitForFunction(
    () => Number(document.querySelector("[type=range]").value) > 288,
  );
  await click("Pause");
  await switchTo("Baseline");
  await p.route("**/api/summary?dataset=revised", async (r) => {
    await new Promise((resolve) => setTimeout(resolve, 500));
    await r.continue().catch(() => {});
  });
  await click("Revised");
  await click("Baseline");
  await p.waitForTimeout(650);
  await count('main[data-dataset="baseline"]', 1);
  await p.unroute("**/api/summary?dataset=revised");
  await p.route("**/api/summary?dataset=revised", (r) =>
    r.fulfill({ status: 503 }),
  );
  await click("Revised");
  await p.getByText(/Revised data unavailable/).waitFor();
  await count(".matrix button", 480);
  await p.unroute("**/api/summary?dataset=revised");
  await click("Retry revised");
  await count('main[data-dataset="revised"]', 1);
  await p.route("**/api/change-request", (r) => r.fulfill({ status: 503 }));
  await p.reload();
  await count(".matrix button", 480);
  await click("Data & Diagnostics");
  await copyAnswers(["A1", "A2", "A3", "A4", "A5"]);
  await p.unroute("**/api/change-request");
  await click("Retry comparison");
  await copyAnswers(["A6", "A7"]);
  await p.addScriptTag({ path: "node_modules/axe-core/axe.min.js" });
  await click("Overview");
  await click("Preview handover");
  const download = async (button, ext, version) => {
    const [file] = await Promise.all([
      p.waitForEvent("download"),
      click(button),
    ]);
    assert.ok(
      file.suggestedFilename().includes(version) &&
        file.suggestedFilename().endsWith(ext),
    );
    const stream = await file.createReadStream();
    const chunks = [];
    for await (const part of stream) chunks.push(part);
    return Buffer.concat(chunks).toString("utf8");
  };
  for (const [version, summary] of [
    ["baseline", s],
    ["revised", revised],
  ]) {
    await click(version === "baseline" ? "Baseline" : "Revised");
    await p.locator('main[data-dataset="' + version + '"] article').waitFor();
    await check("handover-" + version);
    const plain = await download("Plain text", ".txt", version);
    const md = await download("Markdown", ".md", version);
    assert.equal(md.replace(/^#{1,2} /gm, ""), plain);
    assert.ok(plain.startsWith("NightWatch — Shift handover"));
    assert.ok(
      plain.includes(
        summary.total_traffic_gb.toLocaleString("en-US", {
          minimumFractionDigits: 2,
          maximumFractionDigits: 2,
        }) + " GB traffic",
      ),
    );
    assert.ok(plain.includes(summary.unplanned_incidents + " unplanned"));
    assert.ok(
      plain.includes(summary.clean_readings.toLocaleString("en-US") + " clean"),
    );
    assert.ok(
      plain.includes("Recommendations") &&
        plain.includes("Observed") &&
        plain.includes("Official change impact"),
    );
    for (const cell of ids) assert.ok(plain.includes(cell));
    await click("Copy report");
    await p.getByText("Report copied").waitFor();
    assert.equal(
      (await p.evaluate(() => navigator.clipboard.readText())).replaceAll(
        "\r",
        "",
      ),
      plain,
    );
  }
  const origin = await slider.inputValue();
  await p.locator(".recommend .link").first().click();
  await click("Inspect site");
  await count(".tile", 3);
  await click("← Back to Incidents");
  await click("← Back to Shift Handover");
  await interval(origin);
  await p.locator(".handover section").nth(2).locator(".link").first().click();
  await click("Inspect at start");
  await count("dialog .chart", 4);
  await p.keyboard.press("Escape");
  await click("← Back to Shift Handover");
  await interval(origin);
  assert.equal(await p.locator("main").getAttribute("data-dataset"), "revised");
  await p.evaluate(() => {
    window.print = () => {
      window.printCalled = true;
    };
  });
  await click("Print / PDF");
  assert.ok(await p.evaluate(() => window.printCalled));
  await p.emulateMedia({ media: "print" });
  assert.ok(
    (await p.locator(".replay").isHidden()) &&
      (await p.locator(".handover").isVisible()),
  );
  const pdf = await p.pdf({ format: "A4" });
  assert.equal(pdf.subarray(0, 4).toString(), "%PDF");
  await p.emulateMedia({ media: "screen" });
  for (const width of [390, 768, 1366, 1440, 1920]) {
    await p.setViewportSize({ width, height: width === 1366 ? 768 : 900 });
    await check("report" + width);
  }
  console.log("Report exports, print, navigation and dataset checks passed");
  assert.deepEqual(errors, []);
  console.log("Browser checks passed");
} finally {
  await browser.close();
}
