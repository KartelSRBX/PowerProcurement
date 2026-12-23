"use client";

import { useCallback, useEffect, useState } from "react";
import { tb, tr, trn } from "../lib/i18n";
import { api, dec } from "../lib/api";
import { useDemo } from "../lib/mail";
import Narrative from "../components/Narrative";

const pct = (x: number | null | undefined, d = 0) => (x == null ? "–" : `${dec(x * 100, d)}%`);

function Chart({ data, field, suggested, max, label }: { data: any[]; field: "win_rate" | "expected_margin"; suggested?: number[]; max: number; label: string }) {
  const w = 600, h = 120, bw = w / data.length;
  return (
    <svg viewBox={`0 0 ${w} ${h + 40}`} width="100%" role="img" aria-label={label}>
      {data.map((b, i) => {
        const v = b[field] ?? 0;
        const bh = (v / max) * h;
        const best = suggested && b.from === suggested[0];
        return (
          <g key={i}>
            <rect x={i * bw + 3} y={h - bh} width={bw - 6} height={bh} rx={3} fill={best ? "var(--ok)" : "var(--accent)"} opacity={b.usable ? 0.9 : 0.25}>
              <title>{trn("{0}–{1}: {2} quotes, win rate {3}", pct(b.from), pct(b.to), b.n, pct(b.win_rate))}</title>
            </rect>
            <text x={i * bw + bw / 2} y={h + 16} fontSize="15" textAnchor="middle" fill="var(--muted)">{Math.round(b.from * 100)}</text>
            <text x={i * bw + bw / 2} y={h + 34} fontSize="13" textAnchor="middle" fill="var(--muted)">n={b.n}</text>
          </g>
        );
      })}
    </svg>
  );
}

export default function Pricing() {
  const demo = useDemo();
  const [d, setD] = useState<any>(null);
  const [customer, setCustomer] = useState("");
  const [category, setCategory] = useState("");
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const q = new URLSearchParams();
      if (customer) q.set("customer", customer);
      if (category) q.set("category", category);
      setD(await api(`/analytics/pricing?${q}`)); setErr("");
    } catch (e: any) { setErr(e.message); }
  }, [customer, category]);
  useEffect(() => { load(); }, [load]);

  if (!d) return <p>{err || tr("Loading...")}</p>;
  const s = d.summary, sug = d.suggestion;
  const empty = Object.keys(d.sources).length === 0;
  const maxMargin = Math.max(0.01, ...d.buckets.map((b: any) => b.expected_margin ?? 0));

  return (
    <>
      {err && <div className="err">{err}</div>}
      <p className="muted">{tr("Counts how often a quote is accepted at each markup and which markup earns the most (markup × win rate). Quotes made here join the statistics once the customer's answer is recorded. Demo history is synthetic with planted patterns and says nothing about any real market.")}</p>
      <div className="row">
        <select value={customer} onChange={(e) => setCustomer(e.target.value)}><option value="">{tr("all customers")}</option>{d.by_customer.map((c: any) => <option key={c.customer}>{c.customer}</option>)}</select>
        <select value={category} onChange={(e) => setCategory(e.target.value)}><option value="">{tr("all categories")}</option>{d.by_category.map((c: any) => <option key={c.category}>{tb(c.category)}</option>)}</select>
        {demo && <button onClick={async () => { await api("/analytics/demo-history", { method: "POST", json: {} }); load(); }}>{tr("Load synthetic history")}</button>}
        <span className="muted">{tr("sources:")}{" "}{empty ? tr("none yet") : Object.entries(d.sources).map(([k, v]) => `${k} ${v}`).map((x: string) => tb(x)).join(", ")}</span>
      </div>
      {!empty && <Narrative topic="pricing" customer={customer} category={category} />}
      {empty && <section><span className="muted">{tr("No quotes with outcomes yet. Load the synthetic history to see the analysis, or record customer answers on real quotes.")}</span></section>}
      {!empty && (<>
          <div className="kpis">
            <div className="kpi"><div className="v">{s.n}</div><div className="l">{tr("quotes in view")}</div></div>
            <div className="kpi"><div className="v">{pct(s.win_rate)}</div><div className="l">{tr("accepted")}</div></div>
            <div className="kpi"><div className="v">{pct(s.avg_markup, 1)}</div><div className="l">{tr("average markup")}</div></div>
            <div className="kpi"><div className="v">{pct(s.avg_counter_discount, 1)}</div><div className="l">{tr("avg discount asked in counters")}</div></div>
            <div className="kpi" style={{ borderTopColor: "var(--ok)" }}><div className="v">{sug.markup == null ? "–" : pct(sug.markup, 1)}</div><div className="l">{tr("suggested markup")}</div></div>
          </div>
          <section>
            <h2>{tr("Suggestion")}</h2>
            {sug.markup == null ? <span className="muted">{tb(sug.note)}</span> : (<>
                <p style={{ margin: 0 }}>{trn("Quote about {0} markup: expected win rate {1}, margin per euro of cost {2}. Based on {3}{4}, {5} quotes, fitted curve 50% at {6} markup.", <b>{pct(sug.markup, 1)}</b>, pct(sug.win_rate), sug.expected_margin, tb(sug.basis), sug.segment ? ` “${sug.segment}”` : "", sug.n_segment, pct(sug.fit?.midpoint, 1))}</p>
                {sug.at_edge_of_data && <p className="err">{tr("The best point is at the edge of the markups seen so far. The data cannot say whether going further would pay; treat it as a floor or ceiling, not an optimum.")}</p>}
                <p className="muted">{tr("A suggestion only: a person decides the markup on every quote.")}</p>
              </>)}
          </section>
          <div className="grid2">
            <section><h2>{tr("Win rate by markup (%)")}</h2><Chart data={d.buckets} field="win_rate" max={1} label={tr("Win rate by markup")} suggested={sug.markup == null ? undefined : [Math.floor(sug.markup / 0.05) * 0.05]} /><p className="muted">{trn("Faded bars have fewer than {0} quotes.", d.thresholds.min_bucket_n)}</p></section>
            <section><h2>{tr("Expected margin per euro of cost")}</h2><Chart data={d.buckets} field="expected_margin" max={maxMargin} label={tr("Expected margin")} suggested={sug.markup == null ? undefined : [Math.floor(sug.markup / 0.05) * 0.05]} /></section>
          </div>
          <section>
            <h2>{tr("By customer")}</h2>
            <table>
              <thead><tr><th>{tr("Customer")}</th><th>{tr("Category")}</th><th>{tr("Quotes")}</th><th>{tr("Accepted")}</th><th>{tr("Avg markup")}</th><th>{tr("Suggested")}</th><th>{tr("Basis")}</th></tr></thead>
              <tbody>{d.by_customer.map((c: any) => (
                <tr key={c.customer} className="click" onClick={() => setCustomer(c.customer)}>
                  <td>{c.customer}</td><td>{tb(c.category)}</td><td className="num">{c.n}</td><td className="num">{pct(c.win_rate)}</td><td className="num">{pct(c.avg_markup, 1)}</td>
                  <td className="num"><b>{c.suggestion.markup == null ? "–" : pct(c.suggestion.markup, 1)}</b></td><td className="muted">{tb(c.suggestion.basis)}</td>
                </tr>))}</tbody>
            </table>
          </section>
        </>)}
    </>
  );
}
