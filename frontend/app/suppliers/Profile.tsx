"use client";

import { useEffect, useState } from "react";
import { tb, tr, trn, day } from "../lib/i18n";
import { api, dec, fmtDate } from "../lib/api";

export const TIERS = ["vendor", "distributor", "sub_distributor", "reseller"];
export const STATUSES = ["new", "approved", "preferred", "on_hold"];
export const PAYMENTS = ["prepayment", "on_delivery", "deferred", "credit"];
export const CHECK_TAG: Record<string, string> = { working: "ok", under_review: "warn", not_working: "bad", unchecked: "" };
export const CHECK_LABEL: Record<string, string> = { working: "working", under_review: "under review", not_working: "not working", unchecked: "not checked" };
const label = (s: string) => tb(s.replace("_", " "));
const list = (s: string) => [...new Set(s.split(",").map((x) => x.trim()).filter(Boolean))];

export function ProfilePanel({ d, person, run, reopen }: { d: any; person: string; run: (fn: () => Promise<unknown>, reopen?: number) => Promise<void>; reopen: number }) {
  const named = person.trim().length > 0;
  const [f, setF] = useState<any>(null);
  const [disc, setDisc] = useState({ brand: "", description: "" });
  useEffect(() => {
    setF({
      brands: d.brands.join(", "), authorized: [...(d.authorized_brands ?? [])], product_types: d.product_types.join(", "), brand_tiers: { ...d.brand_tiers },
      stock_delivery_days: d.stock_delivery_days ?? "", payment_type: d.payment_type ?? "", partner_status: d.partner_status ?? "",
      website: d.website ?? "", tax_id: d.tax_id ?? "", contract_note: d.contract_note ?? "", has_credit_line: d.has_credit_line,
      credit_line_note: d.credit_line_note ?? "", rebates: d.rebates ?? "",
    });
  }, [d]);
  if (!f) return null;
  const brands = list(f.brands);
  const save = () => run(() => api(`/suppliers/${d.id}`, { method: "PATCH", json: { changed_by: person, changes: {
    brands, authorized_brands: f.authorized.filter((b: string) => brands.some((x) => x.toLowerCase() === b.toLowerCase())), product_types: list(f.product_types),
    brand_tiers: Object.fromEntries(brands.filter((b) => f.brand_tiers[b]).map((b) => [b, f.brand_tiers[b]])),
    stock_delivery_days: f.stock_delivery_days === "" ? null : Number(f.stock_delivery_days),
    payment_type: f.payment_type || null, partner_status: f.partner_status || null, website: f.website || null, tax_id: f.tax_id || null,
    contract_note: f.contract_note || null, has_credit_line: f.has_credit_line, credit_line_note: f.credit_line_note || null, rebates: f.rebates || null,
  } } }), reopen);
  return (
    <>
      <h2 style={{ marginTop: "1rem" }}>{tr("Profile")}</h2>
      <div className="row">
        <label>{tr("Status")}{" "}<select value={f.partner_status} onChange={(e) => setF({ ...f, partner_status: e.target.value })}><option value="">{tr("not set")}</option>{STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></label>
        <label>{tr("Payment")}{" "}<select value={f.payment_type} onChange={(e) => setF({ ...f, payment_type: e.target.value })}><option value="">{tr("not set")}</option>{PAYMENTS.map((s) => <option key={s} value={s}>{label(s)}</option>)}</select></label>
        <label>{tr("Stock delivery, days")}{" "}<input type="number" min={0} style={{ width: "5rem" }} value={f.stock_delivery_days} onChange={(e) => setF({ ...f, stock_delivery_days: e.target.value })} /></label>
      </div>
      <div className="row"><label style={{ flex: 1 }}>{tr("Brands (comma separated)")}{" "}<input style={{ width: "100%" }} value={f.brands} onChange={(e) => setF({ ...f, brands: e.target.value })} /></label></div>
      {brands.length > 0 && (<div className="row">{brands.map((b) => (
          <label key={b}>{b} <select value={f.brand_tiers[b] ?? ""} onChange={(e) => setF({ ...f, brand_tiers: { ...f.brand_tiers, [b]: e.target.value } })}>
            <option value="">{tr("role not set")}</option>{TIERS.map((t) => <option key={t} value={t}>{label(t)}</option>)}</select></label>))}
        </div>)}
      {brands.length > 0 && (<div className="row" data-testid="authorized-brands"><span className="muted" title={tr("Brands the manufacturer has authorized this supplier to sell. Enter it only when you have seen proof; an article of a brand the supplier is not marked for is flagged on offers.")}>{tr("Authorized channel for:")}</span>
          {brands.map((b) => (
            <label key={b}><input type="checkbox" checked={f.authorized.some((x: string) => x.toLowerCase() === b.toLowerCase())}
              onChange={(e) => setF({ ...f, authorized: e.target.checked ? [...f.authorized, b] : f.authorized.filter((x: string) => x.toLowerCase() !== b.toLowerCase()) })} /> {b}</label>))}
        </div>)}
      <div className="row"><label style={{ flex: 1 }}>{tr("Product types (comma separated)")}{" "}<input style={{ width: "100%" }} value={f.product_types} onChange={(e) => setF({ ...f, product_types: e.target.value })} /></label></div>
      <div className="row">
        <label style={{ flex: 1 }}>{tr("Website")}{" "}<input style={{ width: "100%" }} value={f.website} onChange={(e) => setF({ ...f, website: e.target.value })} /></label>
        <label style={{ flex: 1 }}>{tr("Tax number")}{" "}<input style={{ width: "100%" }} value={f.tax_id} onChange={(e) => setF({ ...f, tax_id: e.target.value })} /></label>
        <label style={{ flex: 1 }}>{tr("Contract note")}{" "}<input style={{ width: "100%" }} value={f.contract_note} onChange={(e) => setF({ ...f, contract_note: e.target.value })} /></label>
      </div>
      <div className="row">
        <label><input type="checkbox" checked={f.has_credit_line} onChange={(e) => setF({ ...f, has_credit_line: e.target.checked })} />{" "}{tr("credit line")}</label>
        <input placeholder={tr("credit line note")} style={{ flex: 1 }} value={f.credit_line_note} onChange={(e) => setF({ ...f, credit_line_note: e.target.value })} />
        <input placeholder={tr("rebates")} style={{ flex: 1 }} value={f.rebates} onChange={(e) => setF({ ...f, rebates: e.target.value })} />
      </div>
      <div className="row"><button className="primary" disabled={!named} onClick={save}>{tr("Save profile")}</button>{!named && <span className="muted">{tr("Enter your name at the top.")}</span>}</div>

      <h2 style={{ marginTop: "1rem" }}>{tr("Discounts by brand")}</h2>
      {d.discounts.length === 0 && <div className="muted">{tr("None recorded.")}</div>}
      {d.discounts.map((x: any) => (
        <div key={x.id} className="row" style={{ margin: ".2rem 0" }}><b>{x.brand}</b><span>{x.description}</span>
          <button disabled={!named} onClick={() => run(() => api(`/suppliers/discounts/${x.id}?changed_by=${encodeURIComponent(person)}`, { method: "DELETE" }), reopen)}>{tr("remove")}</button></div>))}
      <div className="row">
        <input list="brand-list" placeholder={tr("brand")} style={{ width: "10rem" }} value={disc.brand} onChange={(e) => setDisc({ ...disc, brand: e.target.value })} />
        <datalist id="brand-list">{brands.map((b) => <option key={b} value={b} />)}</datalist>
        <input placeholder={tr("e.g. 5% from 100 pcs")} style={{ flex: 1 }} value={disc.description} onChange={(e) => setDisc({ ...disc, description: e.target.value })} />
        <button disabled={!named || !disc.brand.trim() || !disc.description.trim()} onClick={() => run(async () => { await api(`/suppliers/${d.id}/discounts`, { method: "POST", json: { ...disc, changed_by: person } }); setDisc({ brand: "", description: "" }); }, reopen)}>{tr("Add discount")}</button>
      </div>
    </>
  );
}

export function ChecksPanel({ d, person, run, reopen }: { d: any; person: string; run: (fn: () => Promise<unknown>, reopen?: number) => Promise<void>; reopen: number }) {
  const named = person.trim().length > 0;
  const [f, setF] = useState({ result: "working", contact_details: "", note: "" });
  return (
    <>
      <h2 style={{ marginTop: "1rem" }}>{tr("Checks")}{" "}<span className={`tag ${CHECK_TAG[d.check_result]}`}>{tb(CHECK_LABEL[d.check_result])}</span></h2>
      <div className="muted">{tr("The newest check counts. A supplier whose newest check says “not working” is left out of new shortlists.")}</div>
      {d.checks.map((c: any) => (
        <div key={c.id} className="row" style={{ margin: ".25rem 0" }}>
          <span className={`tag ${CHECK_TAG[c.result]}`}>{tb(CHECK_LABEL[c.result])}</span>
          <span>{c.checked_by}</span><span className="muted">{fmtDate(c.checked_at)}</span>
          {c.contact_details && <span className="muted">{trn("contact: {0}", c.contact_details)}</span>}{c.note && <span>{tb(c.note)}</span>}
        </div>))}
      <div className="row">
        <select value={f.result} onChange={(e) => setF({ ...f, result: e.target.value })}><option value="working">{tr("working")}</option><option value="under_review">{tr("under review")}</option><option value="not_working">{tr("not working")}</option></select>
        <input placeholder={tr("who we spoke to / contact")} style={{ flex: 1 }} value={f.contact_details} onChange={(e) => setF({ ...f, contact_details: e.target.value })} />
        <input placeholder={tr("note")} style={{ flex: 1 }} value={f.note} onChange={(e) => setF({ ...f, note: e.target.value })} />
        <button className="primary" disabled={!named} onClick={() => run(async () => { await api(`/suppliers/${d.id}/checks`, { method: "POST", json: { ...f, checked_by: person } }); setF({ result: "working", contact_details: "", note: "" }); }, reopen)}>{tr("Record check")}</button>
      </div>
    </>
  );
}

const pc = (v: number | null | undefined) => (v == null ? tr("no data") : `${dec(v, 1)}%`);
const sign = (n: number | null | undefined) => (n == null ? "-" : n > 0 ? `+${n}` : String(n));

/** How the supplier has actually delivered, from the delivery records of its orders. */
export function PerformancePanel({ p }: { p: any }) {
  if (!p) return null;
  const lt = p.lead_time;
  const o = p.orders;
  return (
    <section data-testid="performance">
      <h2 style={{ marginTop: "1rem" }}>{tr("Delivery performance")}</h2>
      <p className="muted">{trn("From the delivery records of its orders: {0} delivered, {1} open{2}, {3} cancelled. Only delivered orders with a date count.", o.delivered, o.open, o.overdue_now > 0 ? ` ${tr("({0} overdue)", o.overdue_now)}` : "", o.cancelled)}</p>
      {p.note && <div className="err">{tb(p.note)}</div>}
      <div className="kpis">
        <div className="kpi" title={tb(p.on_time.against)}><div className="v" style={{ fontSize: "1.2rem" }}>{pc(p.on_time.pct)}</div><div className="l">{trn("on time vs the date in force ({0})", p.on_time.of)}</div></div>
        <div className="kpi" title={tb(p.on_time_first.against)}><div className="v" style={{ fontSize: "1.2rem" }}>{pc(p.on_time_first.pct)}</div><div className="l">{trn("on time vs the first date ({0})", p.on_time_first.of)}</div></div>
        <div className="kpi"><div className="v" style={{ fontSize: "1.2rem" }}>{lt.actual ? `${lt.actual.min}–${lt.actual.max}` : "-"}</div><div className="l">{tr("real lead time, days (min–max)")}</div></div>
        <div className="kpi"><div className="v" style={{ fontSize: "1.2rem" }}>{lt.actual ? `${lt.actual.mean} ± ${lt.actual.stdev}` : "-"}</div><div className="l">{tr("mean ± spread, days")}{lt.quoted_mean != null ? ` ${tr("· quoted {0}", lt.quoted_mean)}` : ""}</div></div>
      </div>
      <div className="muted">
        {lt.actual_minus_quoted != null && <>{trn("On average the goods take {0} days against the quoted lead time.", sign(lt.actual_minus_quoted))}{" "}</>}
        {p.avg_days_late_when_late != null && <>{trn("When late, {0} days.", p.avg_days_late_when_late)}{" "}</>}
        {p.date_moves.later > 0 && <>{trn("The promised date was moved later {0} time(s) on {1} order(s).", p.date_moves.later, p.date_moves.orders)}{" "}</>}{trn("In full: {0}.", tb(p.in_full.note))}</div>
      {p.recent.length > 0 && <table><thead><tr><th>{tr("Order")}</th><th>{tr("Ordered")}</th><th>{tr("Quoted")}</th><th>{tr("Real")}</th><th>{tr("First date")}</th><th>{tr("Date in force")}</th><th>{tr("Delivered")}</th><th>{tr("vs date")}</th><th>{tr("vs first")}</th></tr></thead><tbody>
        {p.recent.map((r: any) => <tr key={r.order_id}><td>{trn("PO #{0}", r.order_id)}</td><td>{day(r.ordered_on)}</td><td className="num">{r.quoted_days ?? "-"}</td><td className="num">{r.actual_days}</td>
          <td>{day(r.first_date) || "-"}</td><td>{day(r.promised_date) || "-"}</td><td>{day(r.delivered_date)}</td>
          <td className={`num ${r.days_vs_promise > 0 ? "err" : ""}`}>{sign(r.days_vs_promise)}</td><td className={`num ${r.days_vs_first > 0 ? "err" : ""}`}>{sign(r.days_vs_first)}</td></tr>)}</tbody></table>}
    </section>
  );
}
