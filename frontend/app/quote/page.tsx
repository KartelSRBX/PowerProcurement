"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { tb, tr, trn } from "../lib/i18n";
import { api, eur, dec, num } from "../lib/api";
import { MailTo, useDemo } from "../lib/mail";
import { usePerson } from "../lib/person";

function Inner() {
  const { person } = usePerson();
  const who = person.trim();
  const params = useSearchParams();
  const [reqs, setReqs] = useState<any[]>([]);
  const demo = useDemo();
  const [rid, setRid] = useState(params.get("request") ?? "");
  const [d, setD] = useState<any>(null);
  const [ranked, setRanked] = useState<any[]>([]);
  const [offerId, setOfferId] = useState<number | null>(null);
  const [markup, setMarkup] = useState(15);
  const [cur, setCur] = useState("EUR");
  const [prev, setPrev] = useState<any>(null);
  const [hint, setHint] = useState<any>(null);
  const [err, setErr] = useState("");

  const refresh = useCallback(async () => {
    if (!rid) { setD(null); return; }
    const [pipeline, items, offers, quotes] = await Promise.all(["pipeline", "items", "offers", "quotes"].map((p) => api(`/requests/${rid}/${p}`)));
    setD({ pipeline, items, offers, quotes });
  }, [rid]);

  useEffect(() => { api<any[]>("/requests").then((r) => setReqs(r.filter((x) => x.status === "confirmed"))).catch((e) => setErr(e.message)); }, []);
  useEffect(() => { setRanked([]); setOfferId(null); setPrev(null); refresh().catch((e) => setErr(e.message)); }, [refresh]);
  useEffect(() => {
    api("/config").then((c: any) => setMarkup(Math.round(c.default_markup * 100))).catch(() => {});
  }, []);
  useEffect(() => {
    const r = reqs.find((x) => String(x.id) === rid);
    if (!r) { setHint(null); return; }
    const q = new URLSearchParams({ customer: r.sender, category: r.parsed?.category ?? "" });
    api(`/analytics/markup-suggestion?${q}`).then(setHint).catch(() => setHint(null));
  }, [rid, reqs]);
  useEffect(() => {
    if (!rid || offerId == null) { setPrev(null); return; }
    const t = setTimeout(() => api(`/requests/${rid}/quote-preview?offer_id=${offerId}&markup=${markup / 100}&currency=${cur}`).then(setPrev).catch((e) => setErr(e.message)), 150);
    return () => clearTimeout(t);
  }, [rid, offerId, markup, cur]);

  async function act(fn: () => Promise<unknown>) {
    setErr("");
    try { await fn(); await refresh(); } catch (e: any) { setErr(e.message); }
  }
  const post = (path: string, json: unknown = {}) => api(path, { method: "POST", json });

  return (
    <>
      <div className="row">
        <select value={rid} onChange={(e) => setRid(e.target.value)}><option value="">{tr("select a confirmed request")}</option>
          {reqs.map((r) => <option key={r.id} value={r.id}>#{r.id} · {r.sender} · {r.subject}</option>)}</select>
        {rid && <Link href={`/requests/${rid}`}>{tr("full pipeline →")}</Link>}
        {d && <span className="tag acc">{trn("stage: {0}", tb(d.pipeline.stage))}</span>}
      </div>
      {err && <div className="err">{err}</div>}
      {!rid && <p className="muted">{tr("Select a request. The offer is built from scored supplier answers, a markup and your approval; nothing reaches the customer without it.")}</p>}
      {d && (<div className="quote-grid">
          <section>
            <h2>{tr("1 · Supplier offers")}</h2>
            <table><tbody>{d.items.map((i: any) => <tr key={i.id}><td className="num">{i.quantity ?? "?"} ×</td><td>{i.description}</td></tr>)}</tbody></table>
            <div className="row">
              {demo && <button onClick={() => act(() => post(`/requests/${rid}/offers/simulate`))}>{tr("Simulate supplier answers (demo)")}</button>}
              <button className="primary" disabled={d.offers.length === 0} onClick={() => act(async () => setRanked((await post(`/requests/${rid}/score`)) as any[]))}>{tr("Score")}</button>
              <span className="muted">{trn("offers: {0}. Supplier letters are prepared on the request page.", d.offers.length)}</span>
            </div>
            {ranked.length > 0 && (<table>
                <thead><tr><th></th><th>{tr("Supplier")}</th><th>{tr("Score")}</th><th>{tr("Cost, EUR")}</th><th>{tr("Lead time, days")}</th></tr></thead>
                <tbody>{ranked.map((r) => (
                  <tr key={r.offer_id} className={r.excluded ? "" : "click"} style={r.excluded ? { opacity: 0.6 } : undefined} onClick={() => !r.excluded && setOfferId(r.offer_id)}>
                    <td><input type="radio" disabled={!!r.excluded} checked={offerId === r.offer_id} readOnly /></td>
                    <td>{r.supplier} ({r.country}){r.flags.length > 0 && <div className="muted">{r.flags.map((x: string) => tb(x)).join("; ")}</div>}{r.excluded && <div className="err">{trn("excluded: {0}", tb(r.excluded))}</div>}</td>
                    <td className="num">{r.excluded ? "—" : <b>{num(r.total)}</b>}</td><td className="num">{eur(r.landed_cost_eur)}<div><span className={`tag ${r.cost_source === "calculation" ? "ok" : "warn"}`} title={tb(r.cost_note)}>{tb(r.cost_source)}</span></div></td><td className="num">{r.lead_time_days}</td>
                  </tr>))}</tbody>
              </table>)}
            <p className="muted">{tr("Scores are computed by code with fixed formulas, not by AI. Cost is a saved landed-cost calculation where there is one (")}<Link href="/calculator">{tr("Calculator")}</Link>{tr("); otherwise a flat estimate of duties and delivery by country.")}</p>
          </section>

          <section>
            <h2>{tr("2 · Customer price")}</h2>
            <div className="row">
              <label>{tr("Markup, %")}{" "}<input type="number" style={{ width: "5rem" }} value={markup} onChange={(e) => setMarkup(Number(e.target.value))} /></label>
              <input type="range" min={-10} max={60} value={markup} onChange={(e) => setMarkup(Number(e.target.value))} />
              <select value={cur} onChange={(e) => setCur(e.target.value)}><option>EUR</option><option>RSD</option><option>USD</option></select>
            </div>
            {hint && hint.markup != null && (<p className="muted">{trn("History suggests about {0}% (expected win rate {1}%, based on {2}, {3} quotes).", dec(hint.markup * 100, 1), dec(hint.win_rate * 100, 0), tb(hint.basis), hint.n_segment)}{" "}<button onClick={() => setMarkup(Math.round(hint.markup * 1000) / 10)}>{trn("Use {0}%", dec(hint.markup * 100, 1))}</button>{" "}
                <Link href="/pricing">{tr("details")}</Link></p>)}
            {!prev && <p className="muted">{tr("Pick a supplier offer on the left.")}</p>}
            {prev && (<>
                <div className="kpis">
                  <div className="kpi"><div className="v">{eur(prev.landed_cost_eur)}</div><div className="l">{trn("cost, EUR · {0}", tb(prev.cost_source))}</div></div>
                  <div className="kpi"><div className="v">{eur(prev.price)}</div><div className="l">{trn("customer price, {0}", prev.currency)}</div></div>
                  <div className="kpi" style={{ borderTopColor: prev.below_cost ? "var(--bad)" : "var(--ok)" }}><div className="v">{eur(prev.margin_eur)}</div><div className="l">{tr("margin, EUR")}</div></div>
                </div>
                {prev.cost_source !== "calculation" && <p className="muted">{trn("This cost is a rough flat estimate ({0}).", tb(prev.cost_note))}{" "}<Link href={`/calculator?request=${rid}&offer=${offerId}`}>{tr("Calculate it")}</Link>{" "}{tr("before quoting a large order.")}</p>}
                {prev.below_cost && <div className="err">{tr("Price is below cost: this quote cannot be taken to an order.")}</div>}
                <button className="primary" disabled={!who || !!prev.excluded} onClick={() => act(() => post(`/requests/${rid}/quotes`, { offer_id: offerId, markup: markup / 100, currency: cur, created_by: who }))}>{tr("Create quote draft")}</button>
                {!who && <span className="muted">{" "}{tr("Enter your name at the top.")}</span>}
              </>)}
          </section>

          <section className="wide">
            <h2>{tr("3 · Letters to the customer")}</h2>
            {d.quotes.length === 0 && <p className="muted">{tr("No drafts yet.")}</p>}
            {d.quotes.map((q: any) => (
              <div className="letter" key={q.id}>
                <div className="row"><b>{trn("Quote #{0}: {1} {2}", q.id, eur(q.price), q.currency)}</b><span className="tag">{trn("markup {0}%", dec(q.markup * 100, 1))}</span><span className="tag">{trn("cost {0} EUR", eur(q.cost_eur))}</span>
                  <span className={`tag ${q.status === "sent" ? "ok" : q.status === "rejected" ? "bad" : "warn"}`}>{q.status === "draft" ? tr("draft") : q.status === "sent" ? tr("sent") : tr("rejected")}</span></div>
                {q.status === "draft" ? (<>
                    <div className="muted">{trn("Subject: {0}", q.subject)}</div>
                    <textarea defaultValue={q.body} onBlur={(e) => e.target.value !== q.body && act(() => api(`/quotes/${q.id}`, { method: "PATCH", json: { body: e.target.value } }))} />
                    <div className="row">
                      <button className="primary" disabled={!who} onClick={() => act(() => post(`/quotes/${q.id}/decision`, { approve: true, decided_by: who }))}>{tr("Approve and send to customer")}<MailTo /></button>
                      <button disabled={!who} onClick={() => act(() => post(`/quotes/${q.id}/decision`, { approve: false, decided_by: who }))}>{tr("Reject")}</button>
                    </div>
                  </>) : <pre className="body-text muted">{q.body}</pre>}
              </div>))}
            {d.quotes.some((q: any) => q.status === "sent") && <p className="muted">{tr("Customer answer, purchase order and invoice request:")}{" "}<Link href={`/requests/${rid}`}>{tr("on the request page")}</Link>.</p>}
          </section>
        </div>)}
    </>
  );
}

export default function Quote() {
  return <Suspense fallback={<p>{tr("Loading...")}</p>}><Inner /></Suspense>;
}
