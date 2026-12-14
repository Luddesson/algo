// Röktest av Testlabbets sida i telefonbredd (390 x 844).
//
//   node tests_backtest/lab_smoke.js <mapp med sidan> [mapp för skärmbilder]
//
// Öppnar översikten och varje körning, och kontrollerar att inget fel skrivs i
// konsolen, att sidan aldrig blir bredare än fönstret, att kurvan och dagens
// prisgraf ritas, att en körning utan affärer säger det och att en körning över
// flera år får staplar per år med ett år utfällt i taget. Slutkod 0 = allt gick,
// 1 = något föll, 77 = playwright finns inte här (pytest hoppar då över testet).
const http = require("http");
const fs = require("fs");
const path = require("path");

let chromium;
try {
  chromium = require("playwright").chromium;
} catch (e) {
  console.log("playwright finns inte här");
  process.exit(77);
}

const TYPES = { ".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8" };

function serve(dir) {
  const server = http.createServer((req, res) => {
    const name = decodeURIComponent(req.url.split("?")[0]);
    const file = path.join(dir, name === "/" ? "index.html" : name);
    if (!file.startsWith(dir) || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      res.writeHead(404);
      res.end("saknas");
      return;
    }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    res.end(fs.readFileSync(file));
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

async function main() {
  const dir = path.resolve(process.argv[2] || "");
  const shots = process.argv[3] ? path.resolve(process.argv[3]) : null;
  if (!fs.existsSync(path.join(dir, "index.html"))) {
    console.log("Ingen index.html i " + dir);
    return 1;
  }
  if (shots) fs.mkdirSync(shots, { recursive: true });
  const server = await serve(dir);
  const base = "http://127.0.0.1:" + server.address().port + "/";
  // Med en mapp för skärmbilder hämtas de riktiga typsnitten, så att bilderna ser ut som sidan gör.
  const proxy = shots && process.env.HTTPS_PROXY ? { proxy: { server: process.env.HTTPS_PROXY, bypass: "127.0.0.1" } } : {};
  const browser = await chromium.launch(proxy);
  const fails = [];
  let runs = [], empty = 0, multi = 0;
  try {
    const context = await browser.newContext({ viewport: { width: 390, height: 844 } });
    const page = await context.newPage();
    page.setDefaultTimeout(15000);
    if (!shots) {                     // testet ska inte bero på nätet: sidan ska fungera med systemets typsnitt
      await context.route(/fonts\.(googleapis|gstatic)\.com/, (r) => r.fulfill({ status: 200, contentType: "text/css", body: "" }));
    }
    page.on("console", (m) => { if (m.type() === "error") fails.push("konsolen: " + m.text()); });
    page.on("pageerror", (e) => fails.push("fel i sidan: " + e.message));

    const fits = async (where) => {
      const [wide, win] = await page.evaluate(() => [document.documentElement.scrollWidth, window.innerWidth]);
      if (wide > win) fails.push(where + ": sidan är " + wide + " px bred i ett fönster på " + win + " px");
    };
    const shot = async (name) => {
      if (!shots) return;
      await page.evaluate(() => { window.scrollTo(0, 0); return document.fonts.ready; });
      await page.screenshot({ path: path.join(shots, name + ".png"), fullPage: true });
    };

    const read = (id) => JSON.parse(fs.readFileSync(path.join(dir, "data", id + ".json"), "utf8"));
    await page.goto(base);
    await page.waitForSelector('#app[data-view="oversikt"][data-ready="1"]');
    await fits("översikten");
    if (!(await page.textContent("#lock")).includes("Låst från")) fails.push("översikten: spärren står inte i sidhuvudet");
    runs = await page.$$eval("a.run", (links) => links.map((a) => a.getAttribute("href")));
    if (!runs.length) fails.push("översikten: inga körningar att öppna");
    await shot("oversikt");

    for (const href of runs) {
      const id = href.slice(3);
      await page.goto(base + href);
      await page.waitForSelector('#app[data-run="' + id + '"][data-ready="1"]');
      await fits(id);
      const holes = read(id).data.holes || [];
      if (holes.length && !(await page.textContent("#app")).includes("saknar data")) {
        fails.push(id + ": rapporten säger inte att " + holes.length + " vardagar saknar data");
      }
      const trades = await page.$$("button.trade");
      if (!trades.length) {
        empty++;
        if (!(await page.textContent("#app")).includes("Inga affärer i den här körningen.")) {
          fails.push(id + ": säger inte att körningen saknar affärer");
        }
      } else {
        await page.waitForSelector("svg.kurva path.eq");
        await page.waitForSelector(".days svg.dagbild rect.ljus");
        let first = trades[0];
        if (await page.$("details.year")) {   // flera år: staplar per år, och bara det senaste året utfällt
          multi++;
          await page.waitForSelector("svg.arsbild path");
          const open = (await page.$$("details.year[open]")).length;
          if (open !== 1) fails.push(id + ": " + open + " år är utfällda från början, det ska vara ett");
          await page.click("details.year:not([open]) > summary");
          try {                       // raderna byggs när året fälls ut, strax efter trycket
            await page.waitForFunction((n) => document.querySelectorAll("button.trade").length > n, trades.length, { timeout: 5000 });
          } catch (e) {
            fails.push(id + ": året fick inga rader när det fälldes ut");
          }
          first = (await page.$$("button.trade"))[0];
          await page.locator("svg.arsbild").hover();
          const year = await page.textContent("svg.arsbild >> xpath=../following-sibling::p");
          if (!/^\d{4}: \d+ affär/.test(year)) fails.push(id + ": årsstaplarna visar inget år när man pekar på dem (" + year + ")");
        }
        await first.click();
        await page.waitForSelector(".panel svg.dagbild rect.ljus");
        if ((await first.getAttribute("aria-expanded")) !== "true") fails.push(id + ": den öppnade affären är inte märkt som öppen");
        const broken = await page.$$eval(".panel .kv > div", (rows) => rows.filter((r) => {
          const line = parseFloat(getComputedStyle(r).lineHeight) || 20;
          return r.getBoundingClientRect().height > line * 1.9;
        }).length);
        if (broken) fails.push(id + ": " + broken + " rader i affärens faktaruta bryts på två rader");
        // peka på kurvan: raden under ska visa en affär
        await page.locator("svg.kurva").hover();
        const read = await page.textContent("svg.kurva >> xpath=../following-sibling::p");
        if (!/affär \d+ av \d+/.test(read)) fails.push(id + ": kurvan visar ingen affär när man pekar på den (" + read + ")");
        await fits(id + " med en affär öppen");
      }
      await shot(id);
    }

    await page.goto(base + "#k-finns-inte");
    await page.waitForSelector('#app[data-view="saknas"][data-ready="1"]');
    await page.click("a.back");
    await page.waitForSelector('#app[data-view="oversikt"][data-ready="1"]');

    // Fältet överst är mintgrönt bara för en körning som klarat grinden: ett underkänt test ska inte se grönt ut.
    // Provdatan har ingen godkänd körning, så samma körning visas en gång till med omdömet utbytt i svaret.
    const failed = runs.map((href) => href.slice(3)).find((id) => read(id).omdome !== "godkänd");
    if (failed) {
      const field = (p) => p.$eval("section.field", (s) => getComputedStyle(s).backgroundColor);
      await page.goto(base + "#k-" + failed);
      await page.waitForSelector('#app[data-run="' + failed + '"][data-ready="1"]');
      const plain = await field(page);
      const other = await context.newPage();
      await other.route("**/data/" + failed + ".json", (r) => r.fulfill({
        status: 200, contentType: TYPES[".json"], body: JSON.stringify(Object.assign(read(failed), { omdome: "godkänd" })) }));
      await other.goto(base + "#k-" + failed);
      await other.waitForSelector('#app[data-run="' + failed + '"][data-ready="1"]');
      const mint = await field(other);
      if (!(await other.textContent("section.field")).includes("utvecklingsdata")) {
        fails.push(failed + ": en godkänd körning säger inte att omdömet bara gäller utvecklingsdatan");
      }
      await other.close();
      // En affär som ligger över natten: utgången hör till en senare dag och ska inte ritas i köpdagens graf.
      const withTrades = runs.map((href) => href.slice(3)).find((id) => read(id).affarer.length);
      if (withTrades) {
        const late = await context.newPage();
        const doc = read(withTrades);
        doc.affarer[doc.affarer.length - 1].d_out = "2031-03-04";
        await late.route("**/data/" + withTrades + ".json", (r) => r.fulfill({
          status: 200, contentType: TYPES[".json"], body: JSON.stringify(doc) }));
        await late.goto(base + "#k-" + withTrades);
        await late.waitForSelector('#app[data-run="' + withTrades + '"][data-ready="1"]');
        const rows = await late.$$("button.trade");
        await rows[rows.length - 1].click();
        await late.waitForSelector(".panel svg.dagbild rect.ljus");
        if (!(await late.textContent(".panel")).includes("4 mar 2031")) fails.push(withTrades + ": en affär över natten visar inte vilken dag den stängdes");
        if (await late.$(".panel svg.dagbild .dot.open")) fails.push(withTrades + ": utgången ritas i köpdagens graf fast affären stängdes en senare dag");
        if (!(await late.$(".panel svg.dagbild .dot"))) fails.push(withTrades + ": ingången ritas inte för en affär över natten");
        await late.close();
      }
      if (plain === mint) fails.push(failed + ": fältet överst har samma färg (" + plain + ") för en underkänd körning som för en godkänd");
    }

    if (shots && runs.length) {       // samma sidor i mörkt läge, bara för ögat
      await page.emulateMedia({ colorScheme: "dark" });
      await shot("oversikt-mork");
      for (const href of runs) {
        const id = href.slice(3);
        await page.goto(base + href);
        await page.waitForSelector('#app[data-run="' + id + '"][data-ready="1"]');
        if (await page.$("button.trade")) {
          await page.waitForSelector(".days svg.dagbild rect.ljus");
          await page.click("button.trade");
          await page.waitForSelector(".panel svg.dagbild rect.ljus");
        }
        await shot(id + "-mork");
      }
    }
  } catch (e) {
    fails.push("avbröts: " + e.message);
  } finally {
    await browser.close();
    server.close();
  }
  console.log(runs.length + " körningar, utan affärer: " + empty + ", med flera år: " + multi);
  fails.forEach((f) => console.log("FEL " + f));
  return fails.length ? 1 : 0;
}

main().then((code) => process.exit(code));
