/* Testlabbet: översikten och rapporten för en körning.
   Inget ramverk och inget bibliotek. All text sätts som textnoder, aldrig som HTML.
   Vyer: #oversikt (eller ingen hash) och #k-<körningens id>. Körningens siffror hämtas
   ur data/<id>.json först när den öppnas, dagens staplar ur data/<id>-dagar-<år>.json. */
(function () {
  "use strict";

  var D = JSON.parse(document.getElementById("lab-data").textContent);
  var app = document.getElementById("app");
  var SVG = "http://www.w3.org/2000/svg";
  var MON = ["jan", "feb", "mar", "apr", "maj", "jun", "jul", "aug", "sep", "okt", "nov", "dec"];
  var DAY = ["sön", "mån", "tis", "ons", "tors", "fre", "lör"];
  var MINUS = "−", NBSP = " ", DOT = " · ", DAY_MS = 864e5;
  var EXIT = { "mål": "på målet", "stopp": "på stoppet", "tid": "när dagen tog slut" };
  var LEGEND = "Varje stapel är en kvart. En ihålig stapel betyder att priset steg, en fylld att det föll. " +
    "Klockslagen är New York-tid, där börsen öppnar 09:30 (oftast 15:30 svensk tid).";

  /* ---------- bygga noder ---------- */

  function add(node, kids) {
    if (kids === null || kids === undefined || kids === false) return node;
    if (Array.isArray(kids)) { kids.forEach(function (k) { add(node, k); }); return node; }
    node.appendChild(typeof kids === "object" ? kids : document.createTextNode(String(kids)));
    return node;
  }
  function make(ns, tag, attrs, kids) {
    var node = ns ? document.createElementNS(ns, tag) : document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      node.setAttribute(k, typeof v === "number" ? f(v) : v);
    });
    return add(node, kids);
  }
  function el(tag, attrs, kids) { return make(null, tag, attrs, kids); }
  function sv(tag, attrs, kids) { return make(SVG, tag, attrs, kids); }
  function f(v) { return Math.round(v * 10) / 10; }

  /* ---------- tal, datum och ord ---------- */

  var formats = {};
  function has(x) { return typeof x === "number" && Number.isFinite(x); }
  function num(x, d) {
    if (!has(x)) return "saknas";
    d = d || 0;
    if (!formats[d]) formats[d] = new Intl.NumberFormat("sv-SE", { minimumFractionDigits: d, maximumFractionDigits: d });
    return formats[d].format(x).replace(/-/g, MINUS);
  }
  function signed(x, d) {              // "+2,6" eller "−0,58"; noll skrivs utan tecken
    if (!has(x)) return "saknas";
    var p = Math.pow(10, d), v = Math.round(x * p) / p;
    return (v > 0 ? "+" : v < 0 ? MINUS : "") + num(Math.abs(v), d);
  }
  function rText(x, d) { return has(x) ? signed(x, d === undefined ? 1 : d) + "R" : "saknas"; }
  function pct(x) { return has(x) ? num(x, 0) + NBSP + "%" : "saknas"; }
  function pfText(pf, trades) { return has(pf) ? num(pf, 2) : trades > 0 ? "inga förluster" : "saknas"; }
  function tone(x) { return has(x) && x > 0 ? "pos" : has(x) && x < 0 ? "neg" : null; }
  function cap(s) { s = String(s); return s.charAt(0).toUpperCase() + s.slice(1); }
  function count(n, one, many) { return num(n, 0) + " " + (n === 1 ? one : many); }
  function decimalsOf(x) { var s = String(x), i = s.indexOf("."); return i < 0 ? 0 : Math.min(4, s.length - i - 1); }

  function ymd(iso) { var p = String(iso).split("-"); return { y: +p[0], m: +p[1], d: +p[2] }; }
  function ms(iso) { var p = ymd(iso); return Date.UTC(p.y, p.m - 1, p.d); }
  function dateText(iso, noYear) { var p = ymd(iso); return p.d + " " + MON[p.m - 1] + (noYear ? "" : " " + p.y); }
  function weekday(iso) { return DAY[new Date(ms(iso)).getUTCDay()]; }
  function periodText(per) {
    if (!per || !per.from || !per.to) return "okänd period";
    return dateText(per.from, per.from.slice(0, 4) === per.to.slice(0, 4)) + " till " + dateText(per.to);
  }
  var stockholm = new Intl.DateTimeFormat("sv-SE", { timeZone: "Europe/Stockholm", year: "numeric", month: "numeric",
    day: "numeric", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
  function whenText(stamp) {           // en tidpunkt i svensk tid: "13 dec 2026 kl. 23:25"
    var t = new Date(stamp), got = {};
    if (!has(t.getTime())) return String(stamp);
    stockholm.formatToParts(t).forEach(function (p) { got[p.type] = p.value; });
    return (+got.day) + " " + MON[got.month - 1] + " " + got.year + " kl. " + got.hour + ":" + got.minute;
  }
  function minutes(hhmm) { var p = hhmm.split(":"); return +p[0] * 60 + +p[1]; }
  function clockText(m) { return ("0" + Math.floor(m / 60)).slice(-2) + ":" + ("0" + (m % 60)).slice(-2); }

  /* ---------- små byggstenar ---------- */

  function pill(verdict) {
    var ok = verdict === "godkänd", no = verdict === "underkänd";
    return el("span", { class: "pill " + (ok ? "ok" : "no") }, [
      ok || no ? el("span", { "aria-hidden": "true" }, ok ? "✓" : "✕") : null, cap(verdict)]);
  }
  function backLink() {
    return el("a", { class: "back", href: "#oversikt" }, [el("span", { "aria-hidden": "true" }, "‹"), "Alla körningar"]);
  }
  function plot(extra) { return el("div", { class: "plot" + (extra ? " " + extra : "") }); }
  function readout(extra) { return el("p", { class: "readout" + (extra ? " " + extra : "") }); }
  function tile(label, value, note, wide) {
    return el("div", { class: "tile" + (wide ? " wide" : "") }, [
      el("span", { class: "lab" }, label), el("span", { class: "val" }, value), el("span", { class: "small" }, note)]);
  }
  function fact(label, value) { return el("div", null, [el("dt", null, label), el("dd", null, value)]); }
  function table(head, rows) {         // första kolumnen är text, resten tal; en cell är text eller { text, tone }
    return el("table", null, [
      el("thead", null, el("tr", null, head.map(function (h, i) { return el("th", { class: i ? "n" : null, scope: "col" }, h); }))),
      el("tbody", null, rows.map(function (r) {
        return el("tr", null, r.map(function (c, i) {
          var cell = c !== null && typeof c === "object" ? c : { text: c };
          return el(i ? "td" : "th", { class: (i ? "n" : "") + (cell.tone ? " " + cell.tone : "") || null, scope: i ? null : "row" },
            cell.text);
        }));
      }))]);
  }

  /* ---------- diagram: gemensamt ---------- */

  var charts = [];                     // diagram som ritas om när bredden ändras: { host, draw, w }
  function chart(host, draw) {
    var c = { host: host, draw: draw, w: 0 };
    charts.push(c);
    paint(c);
    return host;
  }
  function paint(c) {
    var w = c.host.clientWidth;
    if (!c.host.isConnected || w < 60) return;   // inte i sidan än, eller i en hopfälld del
    c.w = w;
    c.host.replaceChildren(c.draw(w));
  }
  function repaint(all) {
    charts = charts.filter(function (c) { return c.host.isConnected; });
    charts.forEach(function (c) { if (all || c.host.clientWidth !== c.w) paint(c); });
  }
  var seenWidth = window.innerWidth, waiting = null;
  window.addEventListener("resize", function () {
    if (window.innerWidth === seenWidth) return;  // mobilens adressfält ändrar bara höjden
    seenWidth = window.innerWidth;
    clearTimeout(waiting);
    waiting = setTimeout(function () { repaint(false); }, 120);
  });

  function niceStep(span, n) {
    var raw = span / n, pow = Math.pow(10, Math.floor(Math.log10(raw))), m = raw / pow;
    return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * pow;
  }
  function ticks(lo, hi, n) {          // jämna steg som täcker lo till hi
    if (hi - lo < 1e-9) hi = lo + 1;
    var step = niceStep(hi - lo, n), a = Math.floor(lo / step + 1e-9), b = Math.ceil(hi / step - 1e-9), list = [];
    for (var i = a; i <= b; i++) list.push(+(i * step).toFixed(6));
    return { list: list, step: step, lo: a * step, hi: b * step };
  }
  function rLabels(yt) {
    var dec = yt.step < 1 ? 1 : 0;
    return yt.list.map(function (v) { return v === 0 ? "0" : signed(v, dec) + "R"; });
  }
  function yAxis(svg, yt, labels, y, x1, x2) {
    yt.list.forEach(function (v, i) {
      svg.appendChild(sv("line", { class: v === 0 ? "zero" : "grid", x1: x1, x2: x2, y1: y(v), y2: y(v) }));
      svg.appendChild(sv("text", { x: x1 - 6, y: y(v) + 4, "text-anchor": "end" }, labels[i]));
    });
  }
  function widest(labels) { return 10 + 7 * Math.max.apply(null, labels.map(function (s) { return s.length; })); }

  /* Peka, dra eller använd piltangenterna: pick(x) ger ett index, show(index eller null) visar det.
     Raden under diagrammet (ro) läses upp först när läsaren själv har valt något. */
  function interact(svg, hit, n, pick, show, ro) {
    var sel = null;
    function go(i) {
      sel = i;
      if (i !== null) ro.setAttribute("aria-live", "polite");
      show(i);
    }
    function at(e) {
      var box = svg.getBoundingClientRect();
      return (e.clientX - box.left) * (svg.viewBox.baseVal.width / box.width);
    }
    hit.addEventListener("pointerdown", function (e) { go(pick(at(e))); });
    hit.addEventListener("pointermove", function (e) { go(pick(at(e))); });
    hit.addEventListener("pointerleave", function (e) { if (e.pointerType === "mouse") go(null); });
    svg.addEventListener("keydown", function (e) {
      var step = e.key === "ArrowRight" ? 1 : e.key === "ArrowLeft" ? -1 : 0;
      if (!step || !n) return;
      e.preventDefault();
      go(sel === null ? (step > 0 ? 0 : n - 1) : Math.max(0, Math.min(n - 1, sel + step)));
    });
  }

  function timeTicks(t0, t1) {         // inre märken: årsskiften när perioden är lång, annars månadsskiften
    var days = (t1 - t0) / DAY_MS, first = new Date(t0), y0 = first.getUTCFullYear(), m0 = first.getUTCMonth(), out = [];
    if (days > 400) {
      for (var y = y0 + 1; Date.UTC(y, 0, 1) < t1; y++) out.push({ t: Date.UTC(y, 0, 1), text: String(y) });
    } else if (days > 35) {
      for (var k = 1; Date.UTC(y0, m0 + k, 1) < t1; k++) {
        var d = new Date(Date.UTC(y0, m0 + k, 1));
        out.push({ t: d.getTime(), text: MON[d.getUTCMonth()] + (d.getUTCMonth() === 0 ? " " + d.getUTCFullYear() : "") });
      }
    }
    return out;
  }

  /* ---------- kurvan ---------- */

  function equityChart(run, ro) {
    var T = run.affarer, n = T.length, t0 = ms(run.period.from), t1 = ms(run.period.to);
    if (t1 <= t0) t1 = t0 + DAY_MS;
    function inside(t) { return Math.max(t0, Math.min(t1, t)); }
    var times = T.map(function (a) { return inside(ms(a.date)); });
    var sums = T.map(function (a) { return a.sum; }), last = sums[n - 1];
    var yt = ticks(Math.min(0, Math.min.apply(null, sums)), Math.max(0, Math.max.apply(null, sums)), 4);
    var labels = rLabels(yt), endText = rText(last, 1), hint = "Dra över kurvan för att läsa av varje affär.";

    return function (W) {
      var L = widest(labels), R = 16 + Math.ceil(7.4 * endText.length), Tp = 22, B = 26;
      var H = Math.round(Math.max(200, Math.min(280, W * 0.55)));
      var pw = W - L - R, ph = H - Tp - B;
      function x(t) { return L + (t - t0) / (t1 - t0) * pw; }
      function y(v) { return Tp + (yt.hi - v) / (yt.hi - yt.lo) * ph; }
      var svg = sv("svg", { class: "kurva", viewBox: "0 0 " + W + " " + H, role: "img", tabindex: "0",
        "aria-label": "Kurva över summan av alla affärer, " + count(n, "affär", "affärer") + ". Den slutar på " +
          rText(last, 2) + ". Piltangenterna går från affär till affär." });
      yAxis(svg, yt, labels, y, L, L + pw);

      if (run.nedgang) {
        var a0 = run.nedgang.from ? x(inside(ms(run.nedgang.from))) : x(t0), a1 = x(inside(ms(run.nedgang.to)));
        svg.appendChild(sv("rect", { class: "dd", x: a0, y: Tp, width: Math.max(2, a1 - a0), height: ph }));
      }
      var d = "M" + f(x(t0)) + " " + f(y(0));
      for (var i = 0; i < n; i++) d += "H" + f(x(times[i])) + "V" + f(y(sums[i]));
      d += "H" + f(x(t1));
      svg.appendChild(sv("path", { class: "wash", d: d + "V" + f(y(0)) + "Z" }));
      svg.appendChild(sv("path", { class: "eq", d: d }));

      var taken = [];                  // etiketter på tidsaxeln får inte ligga på varandra
      function label(px, text, anchor) {
        var w = text.length * 6.6, a = anchor === "start" ? px : anchor === "end" ? px - w : px - w / 2;
        for (var j = 0; j < taken.length; j++) if (a < taken[j][1] + 10 && a + w > taken[j][0] - 10) return false;
        taken.push([a, a + w]);
        svg.appendChild(sv("text", { x: px, y: H - 6, "text-anchor": anchor }, text));
        return true;
      }
      label(L, dateText(run.period.from), "start");
      label(L + pw, dateText(run.period.to), "end");
      timeTicks(t0, t1).forEach(function (tk) {
        if (label(x(tk.t), tk.text, "middle")) {
          svg.appendChild(sv("line", { class: "grid", x1: x(tk.t), x2: x(tk.t), y1: Tp + ph, y2: Tp + ph + 5 }));
        }
      });

      var ey = y(last);
      svg.appendChild(sv("circle", { class: "dot", cx: x(t1), cy: ey, r: 4.5 }));
      svg.appendChild(sv("text", { class: "strong", x: x(t1) + 9, y: ey + 4 }, endText));

      var line = sv("line", { class: "cross", y1: Tp, y2: Tp + ph }), dot = sv("circle", { class: "dot", r: 4.5 });
      var cross = sv("g", { visibility: "hidden" }, [line, dot]);
      var hit = sv("rect", { class: "hit", x: 0, y: 0, width: W, height: H - B });
      add(svg, [cross, hit]);
      ro.textContent = hint;
      interact(svg, hit, n, function (px) {
        var best = 0, gap = Infinity;
        for (var j = 0; j < n; j++) { var g = Math.abs(x(times[j]) - px); if (g < gap) { gap = g; best = j; } }
        return best;
      }, function (j) {
        if (j === null) { cross.setAttribute("visibility", "hidden"); ro.textContent = hint; return; }
        var cx = f(x(times[j])), cy = f(y(sums[j]));
        line.setAttribute("x1", cx); line.setAttribute("x2", cx);
        dot.setAttribute("cx", cx); dot.setAttribute("cy", cy);
        cross.setAttribute("visibility", "visible");
        ro.textContent = dateText(T[j].date) + ", affär " + (j + 1) + " av " + n + ": " + rText(T[j].r, 2) + DOT +
          "summa " + rText(T[j].sum, 2);
      }, ro);
      return svg;
    };
  }

  /* ---------- troligt spann för PF ---------- */

  function spanChart(pf, lo, hi) {
    var top = Math.max(2, Math.min(4, Math.ceil(Math.max(hi, pf) + 0.2)));
    return function (W) {
      var L = 8, R = 12, H = 74, ay = 52, pw = W - L - R;
      function x(v) { return L + Math.min(v, top) / top * pw; }
      var svg = sv("svg", { class: "spann", viewBox: "0 0 " + W + " " + H, role: "img",
        "aria-label": "PF " + num(pf, 2) + " med troligt spann från " + num(lo, 2) + " till " + num(hi, 2) + ". Kravet är 1,3." });
      svg.appendChild(sv("line", { class: "zero", x1: L, x2: L + pw, y1: ay, y2: ay }));
      for (var v = 0; v <= top; v++) {
        svg.appendChild(sv("line", { class: "zero", x1: x(v), x2: x(v), y1: ay, y2: ay + 4 }));
        svg.appendChild(sv("text", { x: x(v), y: H - 6, "text-anchor": "middle" }, String(v) + (v === top && hi > top ? "+" : "")));
      }
      svg.appendChild(sv("line", { class: "ref", x1: x(1.3), x2: x(1.3), y1: 16, y2: ay }));
      svg.appendChild(sv("text", { x: x(1.3), y: 11, "text-anchor": "middle" }, "krav 1,3"));
      svg.appendChild(sv("rect", { class: "span", x: x(lo), y: ay - 20, width: Math.max(3, x(hi) - x(lo)), height: 10, rx: 5 }));
      svg.appendChild(sv("circle", { class: "dot", cx: x(pf), cy: ay - 15, r: 5 }));
      return svg;
    };
  }

  /* ---------- år för år ---------- */

  function barPath(x, y0, w, y1, r) {  // stapel från nollinjen y0 till y1, rundad i dataänden
    var s = y1 < y0 ? 1 : -1;
    return "M" + f(x) + " " + f(y0) + "V" + f(y1 + s * r) + "Q" + f(x) + " " + f(y1) + " " + f(x + r) + " " + f(y1) +
      "H" + f(x + w - r) + "Q" + f(x + w) + " " + f(y1) + " " + f(x + w) + " " + f(y1 + s * r) + "V" + f(y0) + "Z";
  }
  function yearText(r) {
    return r.ar + ": " + count(r.trades, "affär", "affärer") + DOT + rText(r.net_r) + DOT + "PF " + pfText(r.pf, r.trades) +
      (r.hel ? "" : DOT + "del av året");
  }
  function yearChart(rows, ro) {
    var n = rows.length, vals = rows.map(function (r) { return has(r.net_r) ? r.net_r : 0; });
    var yt = ticks(Math.min(0, Math.min.apply(null, vals)), Math.max(0, Math.max.apply(null, vals)), 3);
    var labels = rLabels(yt), hint = "Tryck på ett år för att läsa av det.";
    var best = vals.indexOf(Math.max.apply(null, vals)), worst = vals.indexOf(Math.min.apply(null, vals));

    return function (W) {
      // B rymmer två rader under staplarna: talet under det sämsta året, och årtalen
      var L = widest(labels), R = 8, Tp = 22, B = 44, H = 228, pw = W - L - R, ph = H - Tp - B;
      var band = pw / n, bw = Math.min(24, band * 0.7), every = Math.ceil(36 / band);
      function y(v) { return Tp + (yt.hi - v) / (yt.hi - yt.lo) * ph; }
      function mid(i) { return L + (i + 0.5) * band; }
      var svg = sv("svg", { class: "arsbild", viewBox: "0 0 " + W + " " + H, role: "img", tabindex: "0",
        "aria-label": "Resultat per år i R. Piltangenterna går från år till år. Samma siffror står i tabellen under." });
      var mark = sv("rect", { class: "pick", visibility: "hidden", y: Tp, width: band, height: ph });
      svg.appendChild(mark);
      yAxis(svg, yt, labels, y, L, L + pw);
      rows.forEach(function (r, i) {
        var v = vals[i], y0 = y(0), y1 = y(v), h = Math.abs(y1 - y0);
        if (h >= 0.5) {
          svg.appendChild(sv("path", { class: (v >= 0 ? "up" : "down") + (r.hel ? "" : " partial"),
            d: barPath(mid(i) - bw / 2, y0, bw, y1, Math.min(4, bw / 2, h)) }));
          if (i === best || i === worst) {
            svg.appendChild(sv("text", { class: "strong lbl", x: mid(i), y: v >= 0 ? y1 - 6 : y1 + 15, "text-anchor": "middle" },
              signed(v, 1)));
          }
        }
        if ((n - 1 - i) % every === 0) svg.appendChild(sv("text", { x: mid(i), y: H - 6, "text-anchor": "middle" }, String(r.ar)));
      });
      var hit = sv("rect", { class: "hit", x: L, y: 0, width: pw, height: H });
      svg.appendChild(hit);
      ro.textContent = hint;
      interact(svg, hit, n, function (px) { return Math.max(0, Math.min(n - 1, Math.floor((px - L) / band))); }, function (i) {
        if (i === null) { mark.setAttribute("visibility", "hidden"); ro.textContent = hint; return; }
        mark.setAttribute("x", f(L + i * band));
        mark.setAttribute("visibility", "visible");
        ro.textContent = yearText(rows[i]);
      }, ro);
      return svg;
    };
  }

  /* ---------- en dag med en affär ---------- */

  function dayChart(bars, a, ro) {
    var n = bars.length, marks = closedLater(a) ? [a.entry] : [a.entry, a.exit];
    if (has(a.stop)) marks.push(a.stop);
    if (has(a.target)) marks.push(a.target);
    var lo = Math.min.apply(null, bars.map(function (b) { return b[3]; }).concat(marks));
    var hi = Math.max.apply(null, bars.map(function (b) { return b[2]; }).concat(marks));
    if (hi - lo < 1e-9) { hi += 1; lo -= 1; }
    var pad = (hi - lo) * 0.09;
    lo -= pad; hi += pad;
    var iIn = -1, iOut = -1, later = closedLater(a);   // stängd en senare dag: utgången hör inte hemma i den här grafen
    bars.forEach(function (b, i) { if (b[0] === a.b_in) iIn = i; if (b[0] === a.b_out && !later) iOut = i; });
    var step = n > 1 ? minutes(bars[1][0]) - minutes(bars[0][0]) : 15;
    var hint = "Dra över grafen för att läsa av varje kvart.";

    return function (W) {
      var L = 6, R = 80, Tp = 22, B = 26, H = Math.round(Math.max(210, Math.min(300, W * 0.6)));
      var pw = W - L - R, ph = H - Tp - B, band = pw / n, bw = Math.max(3, Math.min(22, band * 0.6));
      function x(i) { return L + (i + 0.5) * band; }
      function y(p) { return Tp + (hi - p) / (hi - lo) * ph; }
      var svg = sv("svg", { class: "dagbild", viewBox: "0 0 " + W + " " + H, role: "img", tabindex: "0",
        "aria-label": "Prisgraf för " + dateText(a.date) + ". " + (a.side > 0 ? "Köp" : "Sälj") + " in " + a.t_in + " på " +
          num(a.entry, 2) + ", ut " + outWhen(a) + " på " + num(a.exit, 2) + ". Piltangenterna går från kvart till kvart." });
      var mark = sv("rect", { class: "pick", visibility: "hidden", y: Tp, width: band, height: ph });
      svg.appendChild(mark);
      svg.appendChild(sv("line", { class: "grid", x1: L, x2: L + pw, y1: Tp + ph, y2: Tp + ph }));

      function hour(px, text) {
        svg.appendChild(sv("line", { class: "grid", x1: px, x2: px, y1: Tp + ph, y2: Tp + ph + 5 }));
        svg.appendChild(sv("text", { x: px, y: H - 6, "text-anchor": "middle" }, text));
      }
      bars.forEach(function (b, i) { if (minutes(b[0]) % 120 === 0) hour(L + i * band, b[0]); });
      var end = minutes(bars[n - 1][0]) + step;
      if (end % 120 === 0) hour(L + pw, clockText(end));

      var refs = [];                   // mål och stopp: streckade linjer som slutar i namn och tal
      if (has(a.target)) refs.push({ name: "mål", p: a.target });
      if (has(a.stop)) refs.push({ name: "stopp", p: a.stop });
      refs.forEach(function (r) { r.y = y(r.p); r.at = r.y; });
      if (refs.length === 2 && Math.abs(refs[0].y - refs[1].y) < 14) {
        var up = refs[0].y <= refs[1].y ? refs[0] : refs[1], down = up === refs[0] ? refs[1] : refs[0];
        var between = (up.y + down.y) / 2;
        up.at = between - 7; down.at = between + 7;
      }
      refs.forEach(function (r) {
        svg.appendChild(sv("line", { class: "ref", x1: L, x2: L + pw + 4, y1: r.y, y2: r.y }));
        svg.appendChild(sv("text", { x: L + pw + 8, y: r.at + 4 }, r.name + " " + num(r.p, 0)));
      });

      bars.forEach(function (b, i) {
        var dir = b[4] >= b[1] ? "up" : "down", top = y(Math.max(b[1], b[4])), bottom = y(Math.min(b[1], b[4]));
        svg.appendChild(sv("line", { class: "veke " + dir, x1: x(i), x2: x(i), y1: y(b[2]), y2: y(b[3]) }));
        svg.appendChild(sv("rect", { class: "ljus " + dir, x: x(i) - bw / 2, y: top, width: bw, height: Math.max(1.5, bottom - top), rx: 1 }));
      });

      if (iIn >= 0) {                  // in är en fylld punkt, ut en ihålig, med en tunn linje emellan
        var x1 = x(iIn), y1 = y(a.entry);
        if (iOut >= 0) svg.appendChild(sv("line", { class: "path", x1: x1, y1: y1, x2: x(iOut), y2: y(a.exit) }));
        svg.appendChild(sv("circle", { class: "dot", cx: x1, cy: y1, r: 4.5 }));
        if (iOut >= 0) svg.appendChild(sv("circle", { class: "dot open", cx: x(iOut), cy: y(a.exit), r: 4.5 }));
      }

      var hit = sv("rect", { class: "hit", x: 0, y: 0, width: L + pw + 4, height: H });
      svg.appendChild(hit);
      ro.textContent = hint;
      interact(svg, hit, n, function (px) { return Math.max(0, Math.min(n - 1, Math.floor((px - L) / band))); }, function (i) {
        if (i === null) { mark.setAttribute("visibility", "hidden"); ro.textContent = hint; return; }
        mark.setAttribute("x", f(L + i * band));
        mark.setAttribute("visibility", "visible");
        var b = bars[i];
        ro.textContent = "Kvarten från " + b[0] + DOT + "öppning " + num(b[1], 2) + DOT + "högst " + num(b[2], 2) + DOT +
          "lägst " + num(b[3], 2) + DOT + "stängning " + num(b[4], 2);
      }, ro);
      return svg;
    };
  }

  /* ---------- hämta filer ---------- */

  var cache = {};
  function getJson(url) {
    if (!cache[url]) {
      cache[url] = fetch(url).then(function (r) {
        if (!r.ok) throw new Error(url + " gav " + r.status);
        return r.json();
      }).catch(function (e) { delete cache[url]; throw e; });
    }
    return cache[url];
  }
  function loadDay(id, date) {
    return getJson("data/" + id + "-dagar-" + date.slice(0, 4) + ".json").then(function (days) {
      if (!days[date] || !days[date].length) throw new Error("Dagens staplar saknas.");
      return days[date];
    }, function () { throw new Error("Dagens staplar gick inte att hämta."); });
  }
  function dayBox(run, a) {            // prisgrafen för affärens dag, ritad när staplarna har kommit
    var ro = readout("two"), host = plot("day");
    host.textContent = "Hämtar dagen…";
    loadDay(run.id, a.date).then(function (bars) {
      host.textContent = "";
      chart(host, dayChart(bars, a, ro));
    }, function (e) { host.textContent = e.message; });
    return el("div", { class: "chart" }, [host, ro]);
  }

  /* ---------- översikten ---------- */

  function runRow(k) {
    var facts = [periodText(k.period), k.trades ? count(k.trades, "affär", "affärer") : "inga affärer"];
    if (has(k.pf)) facts.push("PF " + num(k.pf, 2));
    facts.push(k.omdome);
    return el("li", null, el("a", { class: "run", href: "#k-" + k.id }, [
      el("span", { class: "when" }, whenText(k.tid)),
      el("span", { class: tone(k.net_r) }, k.trades ? rText(k.net_r) : ""),
      el("span", { class: "go", "aria-hidden": "true" }, "›"),
      el("span", { class: "facts" }, facts.join(DOT)),
      k.not ? el("span", { class: "facts" }, k.not) : null]));
  }
  function testRow(t) {
    var bits = [];
    if (has(t.trades)) bits.push(count(t.trades, "affär", "affärer"));
    if (has(t.pf)) bits.push("PF " + num(t.pf, 2));
    if (has(t.net_r)) bits.push(rText(t.net_r));
    if (has(t.max_dd)) bits.push("största nedgång " + num(t.max_dd, 1) + "R");
    if (has(t.win_rate)) bits.push(pct(t.win_rate) + " vinnare");
    return el("li", null, [el("b", null, (t.test || "Test") + ": "), bits.length ? bits.join(", ") + "." : "inga siffror sparade."]);
  }
  function holesText(holes) {
    var shown = holes.slice(0, 4).map(function (d) { return dateText(d); }).join(", ");
    return count(holes.length, "vardag saknar", "vardagar saknar") + " data: " + shown +
      (holes.length > 4 ? " och " + (holes.length - 4) + " till" : "") + ". Efter ett hål ser en gapregel ett falskt gap.";
  }

  function overview() {
    var d = D.data, here = 0, old = 0, out = [];
    D.ideer.forEach(function (i) { here += i.korningar.length; });
    D.underkanda.forEach(function (u) { old += u.tester.length; });

    out.push(el("section", null, [
      el("h1", { tabindex: "-1" }, "Testlabbet"),
      el("p", { class: "lead" }, "Varje backtest som har körts, vad det gav och om det klarade grinden. " +
        "Grinden är kraven en regel måste klara för att gå vidare.")]));

    var lock = el("section", { class: "locked" }, [
      el("h2", null, "Låst data"),
      el("p", null, "All data från " + dateText(D.last.fran) + " är låst. Den används bara i slutprovet, en gång per idé, " +
        "när regeln är färdig."),
      el("p", null, "Slutprov gjorda: " + num(D.last.slutprov, 0) + ".")]);
    if (d) {
      add(lock, el("p", null, "Testerna här körs på " + periodText({ from: d.first, to: d.last }) + ", " +
        count(d.days, "handelsdag", "handelsdagar") + "."));
      if (d.holes && d.holes.length) add(lock, el("p", { class: "caution" }, holesText(d.holes)));
      if (d.days < 250) {
        add(lock, el("p", { class: "caution" }, "Det är för lite data för att säga något säkert om en regel. " +
          "Riktiga besked kommer först när flera år finns på plats."));
      }
    } else {
      add(lock, el("p", null, "Ingen data är byggd för labbet än."));
    }
    out.push(lock);

    var ideas = el("section", null, [
      el("h2", null, "Idéer som testas här"),
      el("p", { class: "small" }, "Hittills " + count(here + old, "försök", "försök") + ": " + here + " här och " + old +
        " i TradingView. Varje försök räknas, för ju fler regler man provar, desto lättare ser någon av dem bra ut av ren tur.")]);
    if (!D.ideer.length) add(ideas, el("p", null, "Ingen körning har gjorts här än. Den första beställer du i chatten."));
    D.ideer.forEach(function (idea) {
      var k = idea.korningar;
      ideas.appendChild(el("article", { class: "card" }, [
        el("div", { class: "head" }, [el("h3", null, idea.namn), pill(idea.senaste)]),
        el("p", { class: "small" }, "Läge: " + String(idea.stegtext).toLowerCase() + ". " + count(k.length, "körning", "körningar") +
          ", " + count(idea.versioner, "version", "versioner") + ", " +
          count(idea.installningar, "inställning", "olika inställningar") + ". Omdömet gäller den senaste körningen."),
        el("ul", { class: "runs" }, k.map(runRow))]));
    });
    out.push(ideas);

    if (D.underkanda.length) {
      var notes = D.underkanda.map(function (u) { return u.not || ""; });
      var shared = notes.every(function (s) { return s === notes[0]; }) ? notes[0] : "";
      var list = el("div", { class: "old" }, D.underkanda.map(function (u) {
        return el("article", null, [
          el("div", { class: "head" }, [el("h3", null, u.namn), pill("underkänd")]),
          el("p", { class: "small" }, (u.kalla === "tradingview" ? "TradingView" : cap(u.kalla)) + ", " + periodText(u.period) + "." +
            (shared || !u.not ? "" : " " + u.not)),
          u.lardom ? el("p", null, u.lardom) : null,
          el("ul", { class: "tests" }, u.tester.map(testRow))]);
      }));
      out.push(el("section", null, [
        el("h2", null, "Underkända idéer"),
        el("p", { class: "small" }, "Testade i TradingView innan labbet fanns. De körs inte om, men de räknas som försök." +
          (shared ? " " + shared : "")),
        list,
        el("p", { class: "small" }, "Perioden går in i den data som nu är låst. Siffrorna var redan kända när spärren sattes.")]));
    }

    out.push(el("section", { class: "small" }, [
      el("p", null, "Sidan byggdes " + whenText(D.byggd) + ". Loggboken har " + count(D.antal, "rad", "rader") + "."),
      el("p", null, "Nya tester beställer du i chatten.")]));
    return out;
  }

  /* ---------- rapporten ---------- */

  function gateRow(g) {
    var v = g.varde, text;
    if (typeof v === "string") text = v;
    else if (!has(v)) text = g.ok ? "inga förluster" : "saknas";
    else if (/affärer/.test(g.krav)) text = num(v, 0);
    else if (/nedgång/.test(g.krav)) text = num(v, 1) + "R";
    else text = num(v, 2);
    return el("li", { class: g.ok ? "ok" : "no" }, [
      el("span", { class: "mark", "aria-hidden": "true" }, g.ok ? "✓" : "✕"),
      el("span", null, [el("span", { class: "sr" }, g.ok ? "Klarar: " : "Klarar inte: "), cap(g.krav)]),
      el("span", { class: "val" }, text)]);
  }
  function pfTile(run) {
    var key = run.nyckeltal, span = key.pf_span || [], lo = span[0], hi = span[1];
    var box = tile("PF, profit factor", pfText(key.pf, key.trades),
      "Alla vinster delat med alla förluster. Över 1 betyder plus, och grinden kräver 1,3.", true);
    if (has(lo) && has(hi) && has(key.pf)) {
      var verdict = lo < 1 ? "Spannet går under 1. Resultatet kan alltså vara tur."
        : lo < 1.3 ? "Spannet går under kravet 1,3. Det är inte säkert att regeln klarar grinden på annan data."
          : "Hela spannet ligger över kravet 1,3.";
      add(box, [
        chart(plot(), spanChart(key.pf, lo, hi)),
        el("span", null, "Troligt spann: " + num(lo, 2) + " till " + num(hi, 2) + "."),
        el("span", { class: "small" }, verdict + " Punkten är det uppmätta värdet och bandet det troliga spannet. " +
          "Spannet räknas genom att handelsdagarna dras om slumpvis 2" + NBSP + "000 gånger, och det täcker 9 av 10 sådana dragningar.")]);
    } else {
      add(box, el("span", { class: "small" }, "Troligt spann går inte att räkna med så få affärer eller förluster."));
    }
    return box;
  }
  function splitTable(rows) {
    var head = [el("span", { class: "sr" }, "Grupp"), "Affärer", "Vinnare", "Resultat", "PF"];
    return table(head, rows.map(function (r) {
      return [cap(r.label), num(r.trades, 0), pct(r.win_rate), { text: rText(r.net_r), tone: tone(r.net_r) }, pfText(r.pf, r.trades)];
    }));
  }
  function key(open) {                 // samma punkt som i prisgrafen: fylld är in, ihålig är ut
    return sv("svg", { class: "key", viewBox: "0 0 12 12", "aria-hidden": "true" },
      sv("circle", { class: "dot" + (open ? " open" : ""), cx: 6, cy: 6, r: 4 }));
  }
  function closedLater(a) { return !!a.d_out && a.d_out !== a.date; }
  function outWhen(a) { return closedLater(a) ? dateText(a.d_out) + " kl. " + a.t_out : a.t_out; }
  function tradeLine(a) {
    return [key(false), " " + (a.side > 0 ? "Köp" : "Sälj") + " in " + a.t_in + ", ", key(true),
      " ut " + outWhen(a) + " " + (EXIT[a.reason] || a.reason) + ": " + rText(a.r, 2) + "." +
      (closedLater(a) ? " Grafen visar bara köpdagen." : "")];
  }
  function dayFigure(run, a) {
    return el("figure", null, [
      el("figcaption", null, cap(weekday(a.date)) + " " + dateText(a.date)),
      el("p", { class: "small" }, tradeLine(a)),
      dayBox(run, a)]);
  }
  function tradePanel(run, a, i) {
    return el("div", { class: "panel" }, [
      el("p", { class: "small" }, cap(weekday(a.date)) + " " + dateText(a.date) + ", affär " + (i + 1) + " av " + run.affarer.length + "."),
      el("dl", { class: "kv" }, [
        fact([key(false), " In " + a.t_in], num(a.entry, 2)), fact([key(true), " Ut " + outWhen(a)], num(a.exit, 2)),
        fact("Mål", has(a.target) ? num(a.target, 2) : "inget"), fact("Stopp", has(a.stop) ? num(a.stop, 2) : "inget"),
        fact("Risk", num(a.risk, 2) + " punkter"), fact("Summa efter", rText(a.sum, 2))]),
      dayBox(run, a)]);
  }
  function tradeRow(run, a, i, small) {
    var panel = null;
    var button = el("button", { class: "trade", type: "button", "aria-expanded": "false" }, [
      el("span", null, dateText(a.date, true)),
      el("span", null, a.side > 0 ? "Köp" : "Sälj"),
      el("span", null, [a.reason, small ? el("span", { class: "tag" }, "liten risk") : null]),
      el("span", { class: "r " + (tone(a.r) || "") }, rText(a.r, 2)),
      el("span", { class: "chev", "aria-hidden": "true" }, "›")]);
    var wrap = el("div", null, button);
    button.addEventListener("click", function () {
      if (panel) { panel.remove(); panel = null; } else { panel = tradePanel(run, a, i); wrap.appendChild(panel); }
      button.setAttribute("aria-expanded", String(Boolean(panel)));
    });
    return wrap;
  }
  function tradeSection(run) {
    var T = run.affarer, flagged = {}, groups = {}, order = [], yearSum = {};
    ((run.varningar && run.varningar.liten_risk) || []).forEach(function (i) { flagged[i] = true; });
    (run.ar || []).forEach(function (r) { yearSum[r.ar] = r.net_r; });
    T.forEach(function (a, i) {
      var y = a.date.slice(0, 4);
      if (!groups[y]) { groups[y] = []; order.push(y); }
      groups[y].push(i);
    });
    function rows(list) { return list.map(function (i) { return tradeRow(run, T[i], i, flagged[i]); }); }
    var sec = el("section", null, [
      el("h2", null, "Alla affärer"),
      el("p", { class: "small" }, "Tryck på en affär för att se dagen." + (order.length === 1 ? " Alla är från " + order[0] + "." : ""))]);
    if (order.length === 1) return add(sec, el("div", { class: "trades" }, rows(groups[order[0]])));
    order.forEach(function (y, k) {    // ett år i taget; raderna byggs först när året öppnas
      var body = el("div", { class: "trades" }), built = false;
      var box = el("details", { class: "year" }, [
        el("summary", null, [el("span", null, y),
          el("span", { class: "small" }, count(groups[y].length, "affär", "affärer") + ", " + rText(yearSum[y])),
          el("span", { class: "chev", "aria-hidden": "true" }, "›")]),
        body]);
      function fill() { if (!built) { built = true; add(body, rows(groups[y])); } }
      if (k === order.length - 1) { box.setAttribute("open", ""); fill(); }
      box.addEventListener("toggle", function () { if (box.open) { fill(); repaint(false); } });
      sec.appendChild(box);
    });
    return sec;
  }
  function setup(run) {
    var inst = run.installningar || {}, names = Object.keys(run.rattar || {}), rows = [fact("Regel", run.namn || run.ide)];
    var labels = run.rattar || {};
    if (!names.length) names = Object.keys(inst);
    names.forEach(function (k) {
      if (k in inst) rows.push(fact(labels[k] || k, has(inst[k]) ? num(inst[k], decimalsOf(inst[k])) : String(inst[k])));
    });
    rows.push(fact("Kostnad", run.kostnad.text + " per affär"));
    if (run.data) {
      rows.push(fact("Data", periodText({ from: run.data.first, to: run.data.last }) + ", " +
        count(run.data.days, "handelsdag", "handelsdagar")));
    }
    rows.push(fact("Datans kontrollsumma", run.data_sha ? String(run.data_sha).slice(0, 12) : "saknas"));
    rows.push(fact("Kod", !run.kod ? "okänd" : /\+osparat$/.test(run.kod)
      ? run.kod.replace(/\+osparat$/, "") + ", med ändringar som inte var sparade i git" : run.kod));
    rows.push(fact("Körningens id", run.id));
    if (run.not) rows.push(fact("Anteckning", run.not));
    return el("section", null, [el("h2", null, "Så kördes testet"), el("dl", { class: "facts-list" }, rows)]);
  }

  function report(run) {
    var T = run.affarer || [], n = T.length, key = run.nyckeltal || {}, gate = run.grind || [], out = [backLink()];
    var twice = run.dubbel || {};
    var passed = gate.filter(function (g) { return g.ok; }).length;

    out.push(el("section", { class: run.omdome === "godkänd" ? "field ok" : "field" }, [
      el("p", { class: "small" }, "Körd " + whenText(run.tid)),
      el("h1", { tabindex: "-1" }, run.namn || run.ide),
      el("p", null, periodText(run.period) + (run.data ? ", " + count(run.data.days, "handelsdag", "handelsdagar") : "")),
      n ? el("p", { class: "big" }, rText(key.net_r)) : el("h2", null, "Inga affärer i den här körningen."),
      el("p", null, n ? "Totalt resultat efter kostnad. 1R är det du riskerar i en affär."
        : "Regeln gav ingen signal under perioden, så det finns inget att mäta."),
      el("div", { class: "verdict" }, [pill(run.omdome),
        el("span", null, passed === gate.length ? "Klarar alla " + passed + " krav." : "Klarar " + passed + " av " + gate.length + " krav.")]),
      run.omdome === "godkänd" ? el("p", { class: "small" }, "Godkänd gäller bara utvecklingsdatan, som regeln är " +
        "framtagen på. Det är inget löfte framåt: slutprovet på den låsta datan återstår.") : null,
      run.not ? el("p", { class: "small" }, "Anteckning: " + run.not) : null]));

    if (run.data && run.data.days < 250) {
      out.push(el("p", { class: "caution" }, "Testet bygger på bara " + count(run.data.days, "handelsdag", "handelsdagar") +
        ". Det är för lite för att säga något säkert om regeln."));
    }

    if (run.data && run.data.holes && run.data.holes.length) {
      out.push(el("p", { class: "caution" }, count(run.data.holes.length, "vardag", "vardagar") + " i perioden saknar data. " +
        "En affär dagen efter en sådan lucka kan bygga på ett gap som inte fanns."));
    }

    out.push(el("section", null, [
      el("h2", null, "Grinden"),
      el("p", { class: "small" }, "Kraven en regel måste klara för att gå vidare. Till höger står vad körningen fick."),
      el("ul", { class: "gate" }, gate.map(gateRow))]));

    if (!n) { out.push(setup(run)); return out; }

    out.push(el("section", null, [
      el("h2", null, "Nyckeltal"),
      el("div", { class: "tiles" }, [
        tile("Affärer", num(key.trades, 0), "Antal affärer i testet."),
        tile("Vinnare", pct(key.win_rate), "Andel affärer som slutade på plus."),
        tile("Största nedgång", num(key.max_dd, 1) + "R", "Det djupaste fallet från en topp i kurvan."),
        tile("Med dubbel kostnad", "PF " + pfText(twice.pf, n), "Samma affärer om kostnaden vore " + run.kostnad.dubbel +
          ": " + rText(twice.net_r) + " i stället för " + rText(key.net_r) + "."),
        pfTile(run)])]));

    var ro = readout();
    out.push(el("section", null, [
      el("h2", null, "Kurvan"),
      el("p", { class: "small" }, "Summan av alla affärer i R, från första dagen till den sista."),
      el("div", { class: "chart" }, [chart(plot(), equityChart(run, ro)), ro]),
      run.nedgang ? el("p", { class: "small" }, [el("span", { class: "swatch" }), "Största nedgången: " + num(run.nedgang.depth, 1) +
        "R, från " + (run.nedgang.from ? dateText(run.nedgang.from) : "starten") + " till " + dateText(run.nedgang.to) + "."]) : null]));

    var years = run.ar || [], yearSec = el("section", null, [
      el("h2", null, "År för år"),
      el("p", { class: "small" }, "En regel ska gå plus de flesta år, inte bara ett enda. Grinden räknar bara hela år.")]);
    if (years.length > 1) {
      var yro = readout();
      add(yearSec, el("div", { class: "chart" }, [chart(plot(), yearChart(years, yro)), yro]));
    }
    add(yearSec, table(["År", "Affärer", "Resultat", "PF"], years.map(function (r) {
      return [r.ar + (r.hel ? "" : " (del av året)"), num(r.trades, 0), { text: rText(r.net_r), tone: tone(r.net_r) },
        pfText(r.pf, r.trades)];
    })));
    out.push(yearSec);

    out.push(el("section", null, [
      el("h2", null, "Uppdelat"),
      el("h3", null, "Köp och sälj"), splitTable(run.sida || []),
      el("h3", null, "Hur affärerna slutade"), splitTable(run.utgang || []),
      el("p", { class: "small" }, "Mål: priset nådde målet. Stopp: priset nådde stoppet. Tid: affären stängdes när handelsdagen tog slut.")]));

    var small = (run.varningar && run.varningar.liten_risk) || [];
    if (small.length) {
      out.push(el("p", { class: "warn" }, count(small.length, "affär har", "affärer har") + " ett stopp som ligger närmare än " +
        "tio gånger kostnaden. Då ger små rörelser stora R-tal. De är märkta i listan längre ned."));
    }

    var examples = (run.exempel || []).filter(function (i) { return T[i]; });
    if (examples.length) {
      out.push(el("section", null, [
        el("h2", null, examples.length === 3 ? "Tre slumpvis valda dagar" : "Slumpvis valda dagar"),
        el("p", { class: "small" }, "Dagarna är dragna av slumpen, inte utvalda för att se bra ut. " + LEGEND),
        el("div", { class: "days" }, examples.map(function (i) { return dayFigure(run, T[i]); }))]));
    }

    out.push(tradeSection(run));
    out.push(setup(run));
    return out;
  }

  /* ---------- vyer och navigering ---------- */

  var known = {}, turn = 0, started = false, overviewY = 0;
  D.ideer.forEach(function (i) { i.korningar.forEach(function (k) { known[k.id] = true; }); });

  function show(view, nodes, runId) {
    app.dataset.view = view;
    if (runId) app.dataset.run = runId; else delete app.dataset.run;
    app.replaceChildren.apply(app, nodes);
    app.dataset.ready = "1";
    repaint(true);
    if (started) {                     // efter ett byte av vy: läsaren hamnar på rubriken
      var h = app.querySelector("h1");
      if (h) h.focus({ preventScroll: true });
    }
  }
  function showOverview() {
    charts = []; turn++;
    show("oversikt", overview());
    if (started) window.scrollTo(0, overviewY);
  }
  function showMissing() {
    charts = []; turn++;
    if (started) window.scrollTo(0, 0);
    show("saknas", [backLink(), el("section", null, [el("h1", { tabindex: "-1" }, "Finns inte"),
      el("p", null, "Den körningen finns inte i loggboken.")])]);
  }
  function showRun(id) {
    var mine = ++turn;
    charts = [];
    app.dataset.view = "rapport";
    app.dataset.ready = "0";
    delete app.dataset.run;
    app.replaceChildren(backLink(), el("p", null, "Hämtar körningen…"));
    if (started) window.scrollTo(0, 0);
    getJson("data/" + id + ".json").then(function (run) {
      if (mine !== turn) return;
      try {
        show("rapport", report(run), id);
      } catch (e) {
        show("fel", [backLink(), el("p", { class: "caution" }, "Rapporten gick inte att visa.")]);
        throw e;
      }
    }, function () {
      if (mine !== turn) return;
      show("fel", [backLink(), el("p", { class: "caution" }, "Körningen gick inte att hämta. Gå tillbaka och försök igen.")]);
    });
  }
  function route() {
    var h = location.hash.replace(/^#/, "");
    if (app.dataset.view === "oversikt") overviewY = window.scrollY;
    if (!h || h === "oversikt") showOverview();
    else if (h.indexOf("k-") === 0 && known[h.slice(2)]) showRun(h.slice(2));
    else showMissing();
    started = true;
  }

  document.getElementById("lock").textContent = "Låst från " + dateText(D.last.fran);
  if ("scrollRestoration" in history) history.scrollRestoration = "manual";
  window.addEventListener("hashchange", route);
  route();
})();
