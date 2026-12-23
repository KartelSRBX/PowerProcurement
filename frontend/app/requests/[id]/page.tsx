"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { dateLocale, tb, tr, trn, day } from "../../lib/i18n";
import { api, eur, dec, num } from "../../lib/api";
import { MailTo, useDemo } from "../../lib/mail";
import { usePerson } from "../../lib/person";
import { AiOff, aiTag, useAi } from "../../lib/ai";
import { TasksPanel } from "./Tasks";
import { LegalPanel } from "./LegalPanel";
import { Delivery } from "./Delivery";
import { SecondPerson } from "./SecondPerson";
import { ItemNotes } from "./ItemNotes";
import { SavingsBaseline } from "./SavingsBaseline";
import { SupplierInvoice } from "./SupplierInvoice";
import { UrgencyPanel } from "../../components/Urgency";
import { PaysTo } from "../../suppliers/Bank";
import { Comparison, CustomerReply, ExplainScores, Followups, InvoiceRequest, OrderLetters, ReplyPanel } from "./Assist";

export default function RequestPage() {
  const id = useParams<{ id: string }>().id;
  const { person: name } = usePerson();
  const [err, setErr] = useState("");
  const [d, setD] = useState<any>({});
  const [w, setW] = useState({ price: 30, lead_time: 20, reliability: 20, terms: 15, external_risk: 15 });
  const [ranked, setRanked] = useState<any[]>([]);
  const [markup, setMarkup] = useState(15);
  const [cur, setCur] = useState("EUR");
  const demo = useDemo();
  const [stillHolds, setStillHolds] = useState(false);
  const ai = useAi();

  const refresh = useCallback(async () => {
    const [pipeline, items, shortlist, rfqs, offers, quotes, orders, events, outcomes, letters] = await Promise.all(
      ["pipeline", "items", "shortlist", "rfqs", "offers", "quotes", "orders", "price-events", "outcomes", "letters"].map((p) => api(`/requests/${id}/${p}`)),
    );
    setD({ pipeline, items, shortlist, rfqs, offers, quotes, orders, events, outcomes, letters });
  }, [id]);

  useEffect(() => { refresh().catch((e) => setErr(e.message)); }, [refresh]);

  const busy = useRef(false);  // a double click must not send or record twice
  async function act(fn: () => Promise<unknown>) {
    if (busy.current) return;
    busy.current = true;
    setErr("");
    try { await fn(); await refresh(); } catch (e: any) { setErr(e.message); } finally { busy.current = false; }
  }
  const post = (path: string, json: unknown = {}) => api(path, { method: "POST", json });
  const who = name.trim();
  const ctx = { id, who, ai, d, act, post };

  if (!d.pipeline) return <p>{err || tr("Loading...")}</p>;
  const lastQuote = d.quotes.at(-1);
  const sentQuote = [...d.quotes].reverse().find((q: any) => q.status === "sent");
  const inForce = d.orders.some((o: any) => o.delivery_status !== "cancelled");
  const until: string | null = d.offers.find((o: any) => o.id === sentQuote?.offer_id)?.valid_until ?? null;
  const expired = !inForce && until && until < new Date().toLocaleDateString("sv") ? until : null; // sv writes YYYY-MM-DD

  return (
    <>
      <h1>{trn("Request #{0}", id)}{" "}<span className="tag">{tb(d.pipeline.stage)}</span></h1>
      <p className="muted">{trn("Next: {0}", tb(d.pipeline.next))}</p>
            {err && <div className="err">{err}</div>}
      <UrgencyPanel id={id} who={who} />

      <section><h2>{tr("Items")}</h2>
        <table><tbody>{d.items.map((i: any) => <tr key={i.id}><td>{i.quantity ?? "?"} ×</td><td>{i.description}</td></tr>)}</tbody></table>
      </section>

      <section><h2>{tr("Steps 2-3 · Suppliers and target prices")}</h2>
        <button className="primary" onClick={() => act(() => post(`/requests/${id}/discover`))}>{tr("Find suppliers and prices")}</button>
        <p className="muted">{tr("Prices come from synthetic price lists and are labelled unconfirmed.")}{" "}{ai ? tr("AI may add suggestions; they arrive unticked.") : <AiOff what={tr("the pool comes from the rules alone.")} />}</p>
        {d.shortlist.length > 0 && <table><thead><tr><th>{tr("Ask?")}</th><th>{tr("Supplier")}</th><th>{tr("Why")}</th></tr></thead><tbody>
          {d.shortlist.map((s: any) => <tr key={s.id}>
            <td><input type="checkbox" checked={s.selected} onChange={(e) => act(() => post(`/requests/${id}/shortlist/${s.supplier_id}`, { selected: e.target.checked }))} /></td>
            <td>{s.supplier} ({s.country})</td><td className="muted">{s.reason.startsWith("AI suggestion") && <span className="tag acc">AI</span>} {tb(s.reason)}</td></tr>)}</tbody></table>}
      </section>

      <section><h2>{tr("Step 4 · Letters to suppliers (nothing is sent until you approve)")}</h2>
        <button onClick={() => act(() => post(`/requests/${id}/rfqs/draft`))} disabled={d.shortlist.length === 0}>{tr("Draft letters")}</button>
        {d.rfqs.map((r: any) => <div className="letter" key={r.id}>
          <div className="row"><b>{r.supplier}</b><span className="tag">{r.language}</span><span className="tag">{tb(r.status)}</span>{aiTag(r.drafted_by)}</div>
          {r.status === "draft" ? <>
            <textarea defaultValue={r.body} onBlur={(e) => e.target.value !== r.body && act(() => api(`/rfqs/${r.id}`, { method: "PATCH", json: { body: e.target.value } }))} />
            <div className="row">
              <button className="primary" disabled={!who} onClick={() => act(() => post(`/rfqs/${r.id}/decision`, { approve: true, decided_by: who }))}>{tr("Approve and send")}<MailTo /></button>
              <button disabled={!who} onClick={() => act(() => post(`/rfqs/${r.id}/decision`, { approve: false, decided_by: who }))}>{tr("Reject")}</button></div>
          </> : <pre className="muted" style={{ whiteSpace: "pre-wrap" }}>{r.body}</pre>}
        </div>)}
      </section>

      <section><h2>{tr("Step 5 · Offers and scoring")}</h2>
        <ReplyPanel {...ctx} />
        <div className="row">{demo && <button onClick={() => act(() => post(`/requests/${id}/offers/simulate`))}>{tr("Simulate supplier answers (demo only)")}</button>}
          <span className="muted">{trn("{0} offer(s)", d.offers.length)}</span></div>
        <div className="row">{Object.keys(w).map((k) => <label key={k}>{tb(k.replace("_", " "))} {(w as any)[k]}
          <input type="range" min={0} max={100} value={(w as any)[k]} onChange={(e) => setW({ ...w, [k]: Number(e.target.value) })} /></label>)}
          <button onClick={() => act(async () => setRanked(await post(`/requests/${id}/score`, w) as any[]))} disabled={d.offers.length === 0}>{tr("Score")}</button></div>
        {ranked.length > 0 && <table><thead><tr><th>{tr("Supplier")}</th><th>{tr("Total")}</th><th>{tr("price")}</th><th>{tr("lead")}</th><th>{tr("reliab.")}</th><th>{tr("terms")}</th><th>{tr("risk")}</th>{ranked.some((r) => r.scores?.delivery_history != null) && <th>{tr("delivery")}</th>}<th>{tr("Cost EUR")}</th><th>{tr("Days")}</th><th></th></tr></thead><tbody>
          {ranked.map((r) => <tr key={r.offer_id}><td>{r.supplier} ({r.country}){r.flags.length > 0 && <div className="muted">{r.flags.map((x: string) => tb(x)).join("; ")}</div>}{r.signals?.length > 0 && <div data-testid="signals">{r.signals.map((t: string, i: number) => <div key={i} className="tag warn" style={{ display: "block", margin: "2px 0", whiteSpace: "normal" }}>{t}</div>)}</div>}{r.term_flags?.length > 0 && <div className="muted">{r.term_flags.map((x: string) => tb(x)).join("; ")}</div>}{(r.incoterm || r.payment_days != null || r.valid_until) && <div className="muted">{[r.incoterm && `${r.incoterm}${r.incoterm_place ? " " + r.incoterm_place : ""}`, r.payment_days != null && tr("pay in {0} d", r.payment_days), r.valid_until && tr("valid until {0}", day(r.valid_until))].filter(Boolean).join(" · ")}</div>}</td>
            {r.excluded ? <td colSpan={ranked.some((x) => x.scores?.delivery_history != null) ? 6 : 5} className="err">{trn("Excluded: {0}", tb(r.excluded))}</td> : <><td><b>{num(r.total)}</b></td>{["price", "lead_time", "reliability", "terms", "external_risk"].map((c) => <td key={c}>{num(r.scores[c])}</td>)}{ranked.some((x) => x.scores?.delivery_history != null) && <td>{r.scores.delivery_history == null ? "–" : num(r.scores.delivery_history)}</td>}</>}
            <td>{eur(r.landed_cost_eur)}<div><span className={`tag ${r.cost_source === "calculation" ? "ok" : "warn"}`} title={tb(r.cost_note) || tr("saved in the Calculator")}>{tb(r.cost_source)}</span> <Link href={`/calculator?request=${id}&offer=${r.offer_id}`}>{tr("calculate")}</Link></div></td><td>{r.lead_time_days}</td>
            <td>{!r.excluded && <button disabled={!who} onClick={() => act(() => post(`/requests/${id}/quotes`, { offer_id: r.offer_id, markup: markup / 100, currency: cur, created_by: who }))}>{tr("Quote this")}</button>}</td></tr>)}</tbody></table>}
        <div className="row"><label>{tr("Markup %")}{" "}<input type="number" style={{ width: "5rem" }} value={markup} onChange={(e) => setMarkup(Number(e.target.value))} /></label>
          <select value={cur} onChange={(e) => setCur(e.target.value)}><option>EUR</option><option>RSD</option><option>USD</option></select>
          <span className="muted">{tr("Scores are computed by code, not by AI. Demo exchange rates.")}</span></div>
        <ItemNotes id={id} refresh={ranked} />
        <ExplainScores id={id} ai={ai} w={w} disabled={d.offers.length === 0} />
        <Comparison id={id} offers={d.offers.length} />
      </section>

      <Followups {...ctx} />

      <section><h2>{tr("Steps 6-7 · Customer quote and outcome")}</h2>
        {d.quotes.map((q: any) => <div className="letter" key={q.id}>
          <div className="row"><b>{trn("Quote #{0}: {1} {2}", q.id, eur(q.price), q.currency)}</b><span className="tag">{trn("markup {0}%", dec(q.markup * 100, 1))}</span><span className="tag">{trn("cost {0} EUR", eur(q.cost_eur))}</span><span className="tag">{tb(q.status)}</span>{aiTag(q.drafted_by)}
            {q.price_eur < q.cost_eur && <span className="err">{tr("below cost")}</span>}</div>
          {q.status === "draft" ? <>
            <textarea defaultValue={q.body} onBlur={(e) => e.target.value !== q.body && act(() => api(`/quotes/${q.id}`, { method: "PATCH", json: { body: e.target.value } }))} />
            <div className="row"><button className="primary" disabled={!who} onClick={() => act(() => post(`/quotes/${q.id}/decision`, { approve: true, decided_by: who }))}>{tr("Approve and send to customer")}<MailTo /></button>
              <button disabled={!who} onClick={() => act(() => post(`/quotes/${q.id}/decision`, { approve: false, decided_by: who }))}>{tr("Reject")}</button><QuotePdfLink q={q} /></div></> : q.status === "sent" && q.has_pdf ? <QuotePdfLink q={q} /> : null}
        </div>)}
        {sentQuote && <div className="row"><b>{tr("Customer answer:")}</b>
          {["accepted", "rejected", "silence"].map((k) => <button key={k} disabled={!who} onClick={() => act(() => post(`/quotes/${sentQuote.id}/outcome`, { kind: k, confirmed_by: who }))}>{tb(k)}</button>)}
          <button disabled={!who} onClick={() => { const p = Number(prompt(tr("Price named by the customer ({0})", sentQuote.currency))); if (p) act(() => post(`/quotes/${sentQuote.id}/outcome`, { kind: "counter", price: p, confirmed_by: who })); }}>{tr("counter-offer")}</button></div>}
        {sentQuote && <CustomerReply {...ctx} quote={sentQuote} />}
        {d.outcomes.map((o: any) => <div key={o.id} className="muted">{trn("Outcome: {0}{1} (confirmed by {2})", tb(o.kind), o.price ? ` ${tr("at {0} {1}", eur(o.price), o.currency)}` : "", o.confirmed_by)}</div>)}
      </section>

      <section><h2>{tr("Step 8 · Purchase order and invoice request")}</h2>
        <p className="muted">{tr("Only possible after the customer accepted. The budget check must pass.")}</p>
        {expired && <label className="warn-note" style={{ display: "block" }}><input type="checkbox" checked={stillHolds} onChange={(e) => setStillHolds(e.target.checked)} />{" "}
          {trn("The supplier's offer expired on {0}. I asked, and the price still holds.", day(expired))}</label>}
        <button className="primary" disabled={!who || !lastQuote || inForce || (!!expired && !stillHolds)} onClick={() => act(() => post(`/requests/${id}/orders`, { approved_by: who, accept_expired: !!expired && stillHolds }))}>{tr("Approve purchase order")}</button>
        {sentQuote && !inForce && <>{" "}{sentQuote.order_pdf ? <a href={`/api/requests/${id}/order-preview`} target="_blank" rel="noreferrer">{tr("Preview the order PDF")}</a>
          : <span className="muted">{tr("The order goes out without a PDF:")}{" "}<Link href="/settings">{tr("enter your company's details")}</Link></span>}</>}
        {!inForce && <SecondPerson id={id} who={who} act={act} post={post} data={d} />}
        {d.orders.map((o: any) => <div className="letter" key={o.id}>
          <div className="row"><b>{trn("PO #{0}", o.id)}</b><OrderFiles po={o} /><span className="tag">{trn("cost {0} EUR", eur(o.total_eur))}</span>{o.second_by && <span className="tag ok">{trn("confirmed by {0}", o.second_by)}</span>}<span className="tag">{tr("budget checks:")}{" "}{o.budget_checks.within_po_limit && o.budget_checks.not_below_cost ? tr("passed") : tr("failed")}</span></div>
          {o.invoice_requested_by ? <span className="muted">{trn("Invoice requested by {0}", o.invoice_requested_by)}</span>
            : <InvoiceRequest po={o} who={who} act={act} post={post} />}
          <Delivery po={o} who={who} />
          <PaysTo supplierId={o.supplier_id} />
          <SupplierInvoice po={o} who={who} />
          <SavingsBaseline po={o} who={who} />
          <OrderLetters {...ctx} po={o} />
        </div>)}
      </section>

      <LegalPanel id={id} />

      <TasksPanel id={id} who={who} stage={d.pipeline.stage} act={act} post={post} />

      <section><h2>{tr("Price journal")}</h2>
        <table><thead><tr><th>{tr("When")}</th><th>{tr("What")}</th><th>{tr("Amount")}</th><th>{tr("By")}</th></tr></thead><tbody>
          {d.events.map((e: any) => <tr key={e.id}><td>{new Date(e.created_at).toLocaleString(dateLocale())}</td><td>{tb(e.kind.replaceAll("_", " "))}</td><td>{eur(e.amount)} {e.currency}</td><td>{e.actor === "human" && e.actor_id ? e.actor_id : <>{tb(e.actor)}{e.actor_id ? ` (${e.actor_id})` : ""}</>}</td></tr>)}</tbody></table>
      </section>
    </>
  );
}

/** The order as the supplier received it. An order placed without company details, or before documents were kept, has none. */
function OrderFiles({ po }: { po: any }) {
  if (!po.files.length) return null;
  return <span data-testid="order-files">{po.number}{po.files.map((k: string) => <span key={k}>{" · "}<a href={`/api/orders/${po.id}/document/${k}`} target="_blank" rel="noreferrer">{k === "pdf" ? "PDF" : "Excel"}</a></span>)}</span>;
}

/** The quote's PDF; before approval it is a preview, and without company details there is none. */
function QuotePdfLink({ q }: { q: any }) {
  if (q.status !== "sent" && !q.has_pdf) return <span className="muted">{tr("No PDF:")}{" "}<Link href="/settings">{tr("enter your company's details")}</Link></span>;
  return <a href={`/api/quotes/${q.id}/pdf`} target="_blank" rel="noreferrer">PDF{q.vat_rate != null ? ` ${tr("· VAT {0}%", q.vat_rate)}` : ""}</a>;
}
