import assert from "node:assert/strict";
import { chromium } from "playwright-core";
const base = "http://localhost:5173";
async function get(path) {
  const r = await fetch(base + "/api/" + path);
  assert.equal(r.status, 200);
  return r.json();
}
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
    }
  };
  await p.goto(base);
  await count(".matrix button", 480);
  await p.addScriptTag({ path: "node_modules/axe-core/axe.min.js" });
  await check("overview");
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
  await p.selectOption("[aria-label=classifications]", "planned");
  await count("tbody tr", s.planned_incidents);
  await p.selectOption('[aria-label="Sort incidents"]', "Duration ↓");
  await p.locator("tbody button").first().click();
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
  await p.route("**/api/snapshot*", (r) => r.fulfill({ status: 503 }));
  await slider.press("ArrowRight");
  await p.locator("[role=alert]").waitFor();
  await p.unroute("**/api/snapshot*");
  await click("Retry connection");
  await count(".matrix button", 480);
  assert.deepEqual(errors, []);
  console.log("Browser checks passed");
} finally {
  await browser.close();
}
