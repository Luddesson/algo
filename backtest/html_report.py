"""Visuell rapport: en HTML-sida med resultatkurva i R, alla affärer och
några exempeldagar med pris, mål, stopp och in- och utgång.

Sidan är fristående (ingen extern kod), så den kan öppnas i mobilen eller
publiceras som den är.
"""
import html
import json

import pandas as pd

from . import report


BAR = pd.Timedelta(minutes=15)


def _end(ts) -> str:
    """Stapeln är märkt med sin start; affären sker senast när den slutar."""
    return (ts + BAR).strftime("%H:%M")


def _example_days(trades: pd.DataFrame, bars: pd.DataFrame, n: int = 3) -> list:
    """En affär per utgångstyp (mål, stopp, tid), sedan de största."""
    picks = []
    for reason in ("mål", "stopp", "tid"):
        sub = trades[trades["reason"] == reason]
        if len(sub):
            picks.append(sub["pts"].abs().idxmax())
    for i in trades["pts"].abs().sort_values(ascending=False).index:
        if len(picks) >= n:
            break
        if i not in picks:
            picks.append(i)
    days = []
    for i in sorted(picks[:n]):
        t = trades.loc[i]
        day = bars[bars["date"] == t["date"]]
        days.append(dict(
            date=str(t["date"]), side=int(t["side"]), reason=t["reason"],
            entry=round(float(t["entry"]), 1), stop=round(float(t["stop"]), 1),
            target=round(float(t["target"]), 1), exit=round(float(t["exit"]), 1),
            entry_bar=t["entry_time"].strftime("%H:%M"), exit_bar=t["exit_time"].strftime("%H:%M"),
            entry_t=_end(t["entry_time"]), exit_t=_end(t["exit_time"]),
            bars=[[ts.strftime("%H:%M"), round(r.open, 1), round(r.high, 1), round(r.low, 1), round(r.close, 1)]
                  for ts, r in day.iterrows()],
        ))
    return days


def make_html(name: str, period: str, trades: pd.DataFrame, bars: pd.DataFrame,
              cost=report.COST, note: str = "", years=None) -> str:
    cost = report.as_cost(cost)
    r = report.r_series(trades, cost).round(2)
    s = report.stats(r)
    s2 = report.stats(report.r_series(trades, cost.doubled()))
    results = report.gate(trades, cost, years)
    passed = all(ok for _, ok, _ in results)
    rows = [dict(date=str(t.date), side="Köp" if t.side == 1 else "Sälj",
                 entry=round(t.entry, 1), exit=round(t.exit, 1), r=float(rr), reason=t.reason,
                 t_in=_end(t.entry_time), t_out=_end(t.exit_time))
            for t, rr in zip(trades.itertuples(), r)]
    data = dict(trades=rows, days=_example_days(trades, bars) if len(trades) else [])
    gate_html = "".join(
        f'<li class="{"ok" if ok else "no"}"><b>{"Klarar" if ok else "Klarar inte"}</b> {html.escape(label)}: {html.escape(str(val))}</li>'
        for label, ok, val in results)
    verdict = "Godkänd" if passed else "Underkänd"
    e = html.escape
    first, last = (rows[0]["date"], rows[-1]["date"]) if rows else ("–", "–")
    page = TEMPLATE
    for k, v in {
        "TITLE": e(f"{name}: {period}"),
        "NAME": e(name), "PERIOD": e(period), "SPAN": e(f"{first} till {last}"),
        "NET": f"{s['net_r']:+.1f}R", "PF": e(str(s["pf"])), "N": str(s["trades"]),
        "WIN": e(str(s["win_rate"])), "DD": e(str(s["max_dd"])), "PF2": e(str(s2["pf"])),
        "COST": e(cost.label()), "COST2": e(cost.doubled().label()),
        "VERDICT": verdict, "VCLASS": "ok" if passed else "no",
        "GATE": gate_html, "NOTE": e(note),
        "DATA": json.dumps(data, ensure_ascii=False).replace("</", "<\\/"),
    }.items():
        page = page.replace("{{" + k + "}}", v)
    return page


TEMPLATE = r"""<!DOCTYPE html>
<html lang="sv"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{{TITLE}}</title>
<meta name="claude:search" content="Backtestrapport för en enkel handelsregel på Nasdaq 100. Visar resultatkurvan i R, nyckeltal, grinden, en lista över alla affärer och exempeldagar med pris, mål, stopp och in- och utgång. Svart, vitt och mintgrönt.">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Space+Grotesk:wght@500;700&family=Inter:wght@400;600&display=swap" rel="stylesheet">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#0b0b0b);--ink:light-dark(#111,#f2f2f2);--mut:light-dark(#666,#a0a0a0);--line:light-dark(#e4e4e4,#2a2a2a);--mint:#b8f5d0;--mintk:light-dark(#0d6b3a,#b8f5d0);--up:light-dark(#0d7a43,#5fd39a);--dn:light-dark(#c4342b,#ff7b70);--field:light-dark(#b8f5d0,#0f2a1c);--fink:light-dark(#08150e,#b8f5d0)}
:root[data-theme=light]{color-scheme:light}:root[data-theme=dark]{color-scheme:dark}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,sans-serif;overflow-x:clip}
h1,h2,.big{font-family:"Space Grotesk",system-ui,sans-serif;font-weight:700;line-height:1.05;margin:0}
h1{font-size:clamp(30px,6vw,48px)}h2{font-size:24px;margin:0 0 12px}
.wrap{max-width:1240px;margin:0 auto;padding:0 16px}
.top{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.4fr)}
.field{background:var(--field);color:var(--fink);padding:28px 20px}
.field p{margin:6px 0 0}.big{font-size:clamp(56px,12vw,96px)}
.kpi{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px 20px;margin-top:20px}
.kpi b{display:block;font:700 26px "Space Grotesk",sans-serif}.kpi span{font-size:13px}
.chart{padding:24px 20px}
.badge{display:inline-block;padding:4px 12px;border-radius:999px;font-weight:600;font-size:14px;margin-top:14px;border:2px solid currentColor}
.badge.no{color:var(--dn)}.badge.ok{color:var(--up)}
section{padding:32px 0;border-top:1px solid var(--line)}
.note{color:var(--mut);font-size:14px;margin:8px 0 0}
ul.gate{list-style:none;padding:0;margin:0;display:grid;gap:6px}
ul.gate li b{display:inline-block;min-width:6.5em}
li.ok b{color:var(--up)}li.no b{color:var(--dn)}
table{border-collapse:collapse;width:100%;font-size:15px}
th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line)}th{color:var(--mut);font-weight:600;font-size:13px}th.n{text-align:right}
td.n{text-align:right;font-variant-numeric:tabular-nums}
.pos{color:var(--up);font-weight:600}.neg{color:var(--dn);font-weight:600}
.days{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:24px}
.day h3{font:600 16px Inter,sans-serif;margin:0 0 4px}.day p{margin:0 0 8px;color:var(--mut);font-size:14px}
svg{display:block;width:100%;overflow:visible}svg text{font:12px Inter,sans-serif;fill:var(--mut)}
.tip{position:fixed;pointer-events:none;background:var(--ink);color:var(--bg);font-size:13px;padding:6px 8px;border-radius:6px;display:none;z-index:9}
@media(max-width:760px){.top{grid-template-columns:minmax(0,1fr)}}
@media(max-width:600px){table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px;border-bottom:1px solid var(--line)}.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em;text-align:start}.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;color:var(--mut)}.stack td:empty{display:none}}
</style></head><body>
<div class="top">
 <div class="field">
  <h1>{{NAME}}</h1><p>{{PERIOD}}, {{SPAN}}</p>
  <div class="big">{{NET}}</div><p>totalt resultat efter kostnad ({{COST}} per affär)</p>
  <div class="kpi">
   <div><b>{{N}}</b><span>affärer</span></div><div><b>{{PF}}</b><span>vinstfaktor (PF)</span></div>
   <div><b>{{WIN}} %</b><span>vinnande affärer</span></div><div><b>{{DD}}R</b><span>största nedgång</span></div>
  </div>
  <span class="badge {{VCLASS}}">{{VERDICT}}</span>
 </div>
 <div class="chart"><h2>Resultatet affär för affär</h2><p class="note">Summan i R efter varje affär. 1R = det man riskerar i en affär.</p><svg id="eq" height="300"></svg></div>
</div>
<div class="wrap">
<section><h2>Grinden</h2><p class="note" style="margin:0 0 12px">{{NOTE}}</p><ul class="gate">{{GATE}}</ul>
<p class="note">Med dubbel kostnad ({{COST2}}): PF {{PF2}}.</p></section>
<section><h2>Exempeldagar</h2><p class="note" style="margin:0 0 16px">15-minutersstaplar, klockslag i New York-tid (svensk tid är 6 timmar senare). Streckad linje = mål, röd linje = stopp, punkter = in och ut.</p><div class="days" id="days"></div></section>
<section><h2>Alla affärer</h2><table class="stack"><thead><tr><th>Datum</th><th>Riktning</th><th class="n">In</th><th class="n">Ut</th><th class="n">Resultat</th><th>Stängdes</th></tr></thead><tbody id="rows"></tbody></table></section>
</div>
<div class="tip" id="tip"></div>
<script>new MutationObserver(()=>{for(const c of document.querySelectorAll('.stack td:not([data-l])')){let i=0,p=c;while(p=p.previousElementSibling)i+=p.colSpan;c.dataset.l=c.closest('table').rows[0].cells[i]?.textContent||''}}).observe(document,{childList:true,subtree:true})</script>
<script>{
const D={{DATA}};
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmtR=r=>(r>0?'+':'')+r.toFixed(2)+'R';
const why={'mål':'nådde målet','stopp':'stoppades','tid':'stängdes 15:45'};
document.getElementById('rows').innerHTML=D.trades.map(t=>`<tr><td>${esc(t.date)}</td><td>${esc(t.side)}</td><td class="n">${t.entry} <small>${esc(t.t_in)}</small></td><td class="n">${t.exit} <small>${esc(t.t_out)}</small></td><td class="n ${t.r>0?'pos':'neg'}">${fmtR(t.r)}</td><td>${esc(why[t.reason]||t.reason)}</td></tr>`).join('');
const tip=document.getElementById('tip');
const show=(e,h)=>{tip.innerHTML=h;tip.style.display='block';tip.style.left=Math.min(e.clientX+12,innerWidth-200)+'px';tip.style.top=(e.clientY+12)+'px'};
const hide=()=>tip.style.display='none';
const css=v=>getComputedStyle(document.body).getPropertyValue(v).trim();
function eq(){const svg=document.getElementById('eq');const W=svg.clientWidth,H=300,L=44,R=12,T=12,B=28;
 let c=0;const pts=[{x:0,y:0,t:null}].concat(D.trades.map((t,i)=>({x:i+1,y:(c+=t.r),t})));
 const ys=pts.map(p=>p.y),lo=Math.min(0,...ys),hi=Math.max(0,...ys),pad=(hi-lo)*.1||1;
 const X=i=>L+(W-L-R)*i/Math.max(1,pts.length-1),Y=v=>T+(H-T-B)*(1-(v-(lo-pad))/((hi+pad)-(lo-pad)));
 let g='';const step=Math.max(.5,Math.ceil((hi-lo+2*pad)/5*2)/2);
 for(let v=Math.ceil((lo-pad)/step)*step;v<=hi+pad;v+=step)g+=`<line x1="${L}" x2="${W-R}" y1="${Y(v)}" y2="${Y(v)}" stroke="${css('--line')}"/><text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${(+v.toFixed(1))}R</text>`;
 g+=`<line x1="${L}" x2="${W-R}" y1="${Y(0)}" y2="${Y(0)}" stroke="${css('--mut')}"/>`;
 g+=`<text x="${L}" y="${H-6}">start</text><text x="${W-R}" y="${H-6}" text-anchor="end">affär ${pts.length-1}</text>`;
 g+=`<polyline fill="none" stroke="${css('--ink')}" stroke-width="2" points="${pts.map(p=>X(p.x)+','+Y(p.y)).join(' ')}"/>`;
 g+=pts.slice(1).map((p,i)=>`<circle cx="${X(p.x)}" cy="${Y(p.y)}" r="5" fill="${p.t.r>0?css('--up'):css('--dn')}" stroke="${css('--bg')}" stroke-width="2" data-i="${i}"/>`).join('');
 svg.innerHTML=g;
 svg.querySelectorAll('circle').forEach(el=>{const t=D.trades[+el.dataset.i],sum=pts[+el.dataset.i+1].y;
  el.addEventListener('pointerenter',e=>show(e,`${esc(t.date)} ${esc(t.side)}<br>${fmtR(t.r)}, summa ${fmtR(sum)}`));el.addEventListener('pointerleave',hide)});}
function day(d,svg){const W=svg.clientWidth,H=240,L=56,R=12,T=10,B=24;const b=d.bars;
 const vals=b.flatMap(x=>[x[2],x[3]]).concat([d.stop,d.target]);const lo=Math.min(...vals),hi=Math.max(...vals),p=(hi-lo)*.06;
 const n=b.length,X=i=>L+(W-L-R)*(i+.5)/n,Y=v=>T+(H-T-B)*(1-(v-(lo-p))/((hi+p)-(lo-p))),bw=Math.max(2,(W-L-R)/n*.6);
 let g='';
 for(const v of [lo,(lo+hi)/2,hi])g+=`<text x="${L-6}" y="${Y(v)+4}" text-anchor="end">${Math.round(v)}</text>`;
 g+=`<line x1="${L}" x2="${W-R}" y1="${Y(d.target)}" y2="${Y(d.target)}" stroke="${css('--up')}" stroke-width="2" stroke-dasharray="6 4"/>`;
 g+=`<line x1="${L}" x2="${W-R}" y1="${Y(d.stop)}" y2="${Y(d.stop)}" stroke="${css('--dn')}" stroke-width="2"/>`;
 g+=b.map((x,i)=>{const up=x[4]>=x[1],col=up?css('--ink'):css('--mut');const y1=Y(Math.max(x[1],x[4])),y2=Y(Math.min(x[1],x[4]));
  return `<line x1="${X(i)}" x2="${X(i)}" y1="${Y(x[2])}" y2="${Y(x[3])}" stroke="${col}"/><rect x="${X(i)-bw/2}" y="${y1}" width="${bw}" height="${Math.max(1,y2-y1)}" fill="${up?css('--bg'):col}" stroke="${col}" data-i="${i}"/>`}).join('');
 const ix=t=>Math.max(0,b.findIndex(x=>x[0]===t));
 const ei=ix(d.entry_bar),xi=ix(d.exit_bar);
 g+=`<circle cx="${X(ei)+bw/2}" cy="${Y(d.entry)}" r="6" fill="${css('--ink')}" stroke="${css('--bg')}" stroke-width="2"/><text x="${X(ei)+bw/2+9}" y="${Y(d.entry)+4}" style="fill:${css('--ink')}">in</text>`;
 g+=`<circle cx="${X(xi)}" cy="${Y(d.exit)}" r="6" fill="${css('--mintk')}" stroke="${css('--bg')}" stroke-width="2"/><text x="${X(xi)+9}" y="${Y(d.exit)-6}" style="fill:${css('--ink')}">ut</text>`;
 g+=`<text x="${L}" y="${H-4}">${esc(b[0][0])}</text><text x="${W-R}" y="${H-4}" text-anchor="end">${esc(b[n-1][0])}</text>`;
 svg.innerHTML=g;
 svg.querySelectorAll('rect').forEach(el=>{const x=b[+el.dataset.i];el.addEventListener('pointerenter',e=>show(e,`${esc(x[0])}<br>Ö ${x[1]} H ${x[2]}<br>L ${x[3]} S ${x[4]}`));el.addEventListener('pointerleave',hide)});}
const box=document.getElementById('days');
box.innerHTML=D.days.map((d,i)=>`<div class="day"><h3>${esc(d.date)}: ${d.side>0?'köp':'sälj'}, ${esc(why[d.reason]||d.reason)}</h3><p>In ${d.entry} kl ${esc(d.entry_t)}, ut ${d.exit} senast ${esc(d.exit_t)}. Mål ${d.target}, stopp ${d.stop}.</p><svg height="240" id="d${i}"></svg></div>`).join('')||'<p>Inga affärer.</p>';
function draw(){eq();D.days.forEach((d,i)=>day(d,document.getElementById('d'+i)))}
const ro=new ResizeObserver(draw);ro.observe(document.body);
}</script>
</body></html>
"""
