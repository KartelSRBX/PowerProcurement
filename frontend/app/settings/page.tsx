"use client";

import { useCallback, useEffect, useState } from "react";
import { tb, tr, trn, day } from "../lib/i18n";
import { api, fmtDate, dec } from "../lib/api";
import { usePerson } from "../lib/person";
import { AiUsage } from "./AiUsage";
import { CompanyPanel, MailPanel } from "./Company";
import { Duties } from "./Duties";
import { UsersPanel } from "./Users";

export default function Settings() {
  const { person } = usePerson();
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [provider, setProvider] = useState("mock");
  const [model, setModel] = useState("");
  const [key, setKey] = useState("");
  const [fxSource, setFxSource] = useState("manual");
  const [rsd, setRsd] = useState("");
  const [usd, setUsd] = useState("");
  const [dhWeight, setDhWeight] = useState("0");
  const [dhMin, setDhMin] = useState("3");
  const [invTol, setInvTol] = useState("1");
  const [sig, setSig] = useState({ price: "10", pct: "25", days: "3" });
  const [sm, setSm] = useState({ silent: "3", offer: "3", contract: "90" });
  const [urg, setUrg] = useState("2");
  const [rc, setRc] = useState({ months: "12", warn: "30" });
  const [ab, setAb] = useState({ a: "80", b: "95", x: "0.5", y: "1", win: "12", min: "3" });
  const [sp, setSp] = useState({ over: "0", newSup: false, bank: "0", red: false });

  const load = useCallback(async () => {
    try {
      const s = await api<any>("/settings");
      setD(s); setProvider(s.ai.provider); setModel(s.ai.model);
      setFxSource(s.fx.source); setRsd(String(s.fx.manual_rsd_per_eur)); setUsd(String(s.fx.manual_usd_per_eur));
      setDhWeight(String(s.scoring.delivery_history_weight)); setDhMin(String(s.scoring.delivery_history_min_orders));
      setInvTol(String(s.invoices.tolerance_pct));
      setSig({ price: String(s.signals.price_rise_pct), pct: String(s.signals.lead_rise_pct), days: String(s.signals.lead_rise_days) });
      setSm({ silent: String(s.summary.silent_days), offer: String(s.summary.offer_days), contract: String(s.summary.contract_days) });
      setUrg(String(s.urgency.warn_days));
      setRc({ months: String(s.rechecks.months), warn: String(s.rechecks.warn_days) });
      setAb({ a: String(s.abcxyz.a_pct), b: String(s.abcxyz.b_pct), x: String(s.abcxyz.x_max), y: String(s.abcxyz.y_max), win: String(s.abcxyz.window_months), min: String(s.abcxyz.min_months) });
      setSp({ over: String(s.second.over_eur), newSup: s.second.new_supplier, bank: String(s.second.bank_days), red: s.second.legal_red });
      setErr("");
    } catch (e: any) { setErr(e.message); }
  }, []);
  useEffect(() => { load(); }, [load]);

  const named = person.trim().length > 0;
  async function run(fn: () => Promise<void>) {
    setErr(""); setNote(null);
    try { await fn(); } catch (e: any) { setErr(e.message); }
  }
  const saveAi = (clear = false) => run(async () => {
    const s = await api<any>("/settings/ai", { method: "PUT", json: { changed_by: person, provider, model, api_key: key, clear_key: clear } });
    setD(s); setKey(""); setProvider(s.ai.provider); window.dispatchEvent(new Event("pp-settings")); setNote({ ok: true, text: clear ? tr("Key removed.") : tr("Saved.") });
  });
  const testAi = () => run(async () => {
    const r = await api<any>("/settings/ai/test", { method: "POST", json: {} });
    setNote({ ok: r.ok, text: r.detail });
  });
  const saveFx = () => run(async () => {
    const s = await api<any>("/settings/fx", { method: "PUT", json: { changed_by: person, source: fxSource, rsd_per_eur: Number(rsd), usd_per_eur: Number(usd) } });
    setD(s); setNote({ ok: true, text: tr("Exchange rates saved.") });
  });
  const saveScoring = () => run(async () => {
    const s = await api<any>("/settings/scoring", { method: "PUT", json: { changed_by: person, delivery_history_weight: Number(dhWeight), delivery_history_min_orders: Number(dhMin) } });
    setD(s); setNote({ ok: true, text: tr("Scoring settings saved.") });
  });
  const saveSignals = () => run(async () => {
    const s = await api<any>("/settings/signals", { method: "PUT", json: { changed_by: person, price_rise_pct: Number(sig.price), lead_rise_pct: Number(sig.pct), lead_rise_days: Number(sig.days) } });
    setD(s); setNote({ ok: true, text: tr("Signal thresholds saved.") });
  });
  const saveSummary = () => run(async () => {
    const s = await api<any>("/settings/summary", { method: "PUT", json: { changed_by: person, silent_days: Number(sm.silent), offer_days: Number(sm.offer), contract_days: Number(sm.contract) } });
    setD(s); setNote({ ok: true, text: tr("Summary limits saved.") });
  });
  const saveUrgency = () => run(async () => {
    const s = await api<any>("/settings/urgency", { method: "PUT", json: { changed_by: person, warn_days: Number(urg) } });
    setD(s); setNote({ ok: true, text: tr("Urgency setting saved.") });
  });
  const saveAbc = () => run(async () => {
    const s = await api<any>("/settings/abcxyz", { method: "PUT", json: { changed_by: person, a_pct: Number(ab.a), b_pct: Number(ab.b), x_max: Number(ab.x), y_max: Number(ab.y), window_months: Number(ab.win), min_months: Number(ab.min) } });
    setD(s); setNote({ ok: true, text: tr("ABC/XYZ boundaries saved.") });
  });
  const saveSecond = () => run(async () => {
    const s = await api<any>("/settings/second", { method: "PUT", json: { changed_by: person, over_eur: Number(sp.over), new_supplier: sp.newSup, bank_days: Number(sp.bank), legal_red: sp.red } });
    setD(s); setNote({ ok: true, text: tr("Second-person rules saved.") });
  });
  const saveRechecks = () => run(async () => {
    const s = await api<any>("/settings/rechecks", { method: "PUT", json: { changed_by: person, months: Number(rc.months), warn_days: Number(rc.warn) } });
    setD(s); setNote({ ok: true, text: tr("Re-check settings saved.") });
  });
  const saveInvoices = () => run(async () => {
    const s = await api<any>("/settings/invoices", { method: "PUT", json: { changed_by: person, tolerance_pct: Number(invTol) } });
    setD(s); setNote({ ok: true, text: tr("Invoice tolerance saved.") });
  });
  const refreshFx = () => run(async () => {
    const s = await api<any>("/settings/fx/refresh", { method: "POST", json: { changed_by: person } });
    setD(s); setFxSource("nbs"); setNote({ ok: true, text: tr("Fetched National Bank of Serbia rates for {0}.", s.fetched) });
  });

  if (!d) return <p>{err || tr("Loading...")}</p>;
  const k = d.ai.key;
  return (
    <>
      {err && <div className="err">{err}</div>}
      {note && <div className={note.ok ? "ok-note" : "err"}>{tb(note.text)}</div>}
      {!named && <div className="muted">{tr("Enter your name at the top: every change here is recorded with it.")}</div>}

      <CompanyPanel d={d} person={person} run={run} saved={(s, text) => { setD(s); setNote({ ok: true, text }); }} />
      <MailPanel d={d} person={person} />

      <section>
        <h2>{tr("AI (Anthropic Claude)")}</h2>
        <p className="muted">{tr("Used to read customer emails into requests. Without a key the app still works end to end on templates. Calls are billed to your key, so set a spend limit in the Anthropic console first.")}</p>
        <div className="row">
          <label>{tr("Provider")}{" "}<select value={provider} onChange={(e) => setProvider(e.target.value)}>
            <option value="mock">{tr("mock (no calls, recorded answers)")}</option><option value="anthropic">{tr("anthropic (live)")}</option></select></label>
          <label>{tr("Model")}{" "}<input value={model} onChange={(e) => setModel(e.target.value)} /></label>
        </div>
        <div className="row">
          <label>{tr("API key")}{" "}<input type="password" autoComplete="off" placeholder={k.set ? tr("saved ({0}), leave empty to keep", tb(k.hint)) : tr("sk-ant-...")} value={key} onChange={(e) => setKey(e.target.value)} style={{ minWidth: "22rem" }} /></label>
          <button className="primary" disabled={!named} onClick={() => saveAi(false)}>{tr("Save")}</button>
          <button disabled={!k.set} onClick={testAi}>{tr("Test key")}</button>
          {k.source === "app" && <button disabled={!named} onClick={() => confirm(tr("Remove the saved key?")) && saveAi(true)}>{tr("Remove key")}</button>}
        </div>
        <p className="muted">
          {k.set ? tr("A key is set ({0}, ends in {1}).", k.source === "env" ? tr("from the server environment") : tr("saved here"), tb(k.hint)) : tr("No key set.")}{" "}{tr("The key is stored encrypted on the server and is never shown again or sent back to the browser. If you move the database to another machine, enter the key again.")}</p>
        <AiUsage d={d} person={person} run={run} saved={(s, text) => { setD(s); setNote({ ok: true, text }); }} />
      </section>

      <section>
        <h2>{tr("Exchange rates")}</h2>
        <p className="muted">{trn("Used to turn RSD and USD prices into EUR everywhere (matching, offers, quotes). The National Bank of Serbia publishes middle rates daily; the app reads them through a public JSON mirror ({0}) and keeps every fetched rate.", <code>{d.fx.url}</code>)}</p>
        <div className="row">
          <label><input type="radio" checked={fxSource === "nbs"} onChange={() => setFxSource("nbs")} />{" "}{tr("National Bank of Serbia (middle rate)")}</label>
          <label><input type="radio" checked={fxSource === "manual"} onChange={() => setFxSource("manual")} />{" "}{tr("Manual")}</label>
        </div>
        <div className="row">
          <label>{tr("RSD per 1 EUR")}{" "}<input value={rsd} onChange={(e) => setRsd(e.target.value)} disabled={fxSource === "nbs"} /></label>
          <label>{tr("USD per 1 EUR")}{" "}<input value={usd} onChange={(e) => setUsd(e.target.value)} disabled={fxSource === "nbs"} /></label>
          <button className="primary" disabled={!named} onClick={saveFx}>{tr("Save")}</button>
          <button disabled={!named} onClick={refreshFx}>{tr("Fetch from NBS now")}</button>
        </div>
        <p className="muted">{trn("In use now: 1 EUR = {0} RSD = {1} USD (", dec(d.fx.rsd_per_eur, 4), dec(d.fx.usd_per_eur, 4))}{d.fx.source === "nbs" ? tr("NBS, rate date {0}", d.fx.rate_date ?? "–") : tr("manual")}{tr("). With NBS selected the app refreshes the rate about every six hours; if the fetch fails it keeps the last good one.")}</p>
        {d.fx.history.length > 0 && (<table>
            <thead><tr><th>{tr("Rate date")}</th><th>{tr("RSD per EUR")}</th><th>{tr("USD per EUR")}</th><th>{tr("Fetched")}</th></tr></thead>
            <tbody>{d.fx.history.map((h: any, i: number) => (
              <tr key={i}><td>{day(h.rate_date)}</td><td className="num">{dec(h.rsd_per_eur, 4)}</td><td className="num">{dec(h.usd_per_eur, 4)}</td><td className="muted">{fmtDate(h.fetched_at)}</td></tr>
            ))}</tbody>
          </table>)}
      </section>
      <section>
        <h2>{tr("Scoring")}</h2>
        <p className="muted">{tr("Delivery history is an extra criterion in the supplier ranking, worked out from the delivery records of the supplier’s delivered orders (the share that came on time, against the date in force and against the first date). Weight 0 keeps it off. A supplier counts only with at least the number of delivered orders below; for a supplier with fewer, the criterion is left out and the ranking says so. The other weights are set on each request.")}</p>
        <div className="row">
          <label>{tr("Weight of delivery history (0–100)")}{" "}<input type="number" min={0} max={100} style={{ width: "5rem" }} value={dhWeight} onChange={(e) => setDhWeight(e.target.value)} data-testid="dh-weight" /></label>
          <label>{tr("Delivered orders needed")}{" "}<input type="number" min={2} max={50} style={{ width: "5rem" }} value={dhMin} onChange={(e) => setDhMin(e.target.value)} data-testid="dh-min" /></label>
          <button className="primary" disabled={!named || !(Number(dhWeight) >= 0 && Number(dhWeight) <= 100) || !(Number(dhMin) >= 2 && Number(dhMin) <= 50)} onClick={saveScoring}>{tr("Save")}</button>
        </div>
        <p className="muted">{d.scoring.delivery_history_weight > 0 ? tr("In use: weight {0}, from {1} delivered orders.", d.scoring.delivery_history_weight, d.scoring.delivery_history_min_orders) : tr("Off.")}</p>
      </section>
      <section>
        <h2>{tr("Article signals")}</h2>
        <p className="muted">{tr("On a request, an offer is flagged when its unit price for an article is this many percent above the last price paid (from an accepted invoice with lines) or ordered for the same article, or when its lead time is longer than the last order’s by both the days and the percent below. The history is this company’s own orders only; a flag is a warning and never changes a score.")}</p>
        <div className="row">
          <label>{tr("Price rise, %")}{" "}<input type="number" min={0} max={500} style={{ width: "5rem" }} value={sig.price} onChange={(e) => setSig({ ...sig, price: e.target.value })} data-testid="sig-price" /></label>
          <label>{tr("Lead time rise, %")}{" "}<input type="number" min={0} max={1000} style={{ width: "5rem" }} value={sig.pct} onChange={(e) => setSig({ ...sig, pct: e.target.value })} /></label>
          <label>{tr("and at least, days")}{" "}<input type="number" min={0} max={365} style={{ width: "5rem" }} value={sig.days} onChange={(e) => setSig({ ...sig, days: e.target.value })} /></label>
          <button className="primary" disabled={!named || [sig.price, sig.pct, sig.days].some((x) => x === "" || Number(x) < 0)} onClick={saveSignals}>{tr("Save")}</button>
        </div>
        <p className="muted">{trn("In use: price +{0}%, lead time +{1}% and +{2} days.", d.signals.price_rise_pct, d.signals.lead_rise_pct, d.signals.lead_rise_days)}</p>
      </section>

      <UsersPanel />

      <section>
        <h2>{tr("Daily summary")}</h2>
        <p className="muted">{tr("The Today page lists a supplier as silent when a request for quotation went out this many days ago with no offer entered; an offer when its validity date is this many days away or past; a contract when it ends within this many days or has ended.")}</p>
        <div className="row">
          <label>{tr("Silent after, days")}{" "}<input type="number" min={1} max={60} style={{ width: "5rem" }} value={sm.silent} onChange={(e) => setSm({ ...sm, silent: e.target.value })} data-testid="sum-silent" /></label>
          <label>{tr("Offer runs out within, days")}{" "}<input type="number" min={0} max={30} style={{ width: "5rem" }} value={sm.offer} onChange={(e) => setSm({ ...sm, offer: e.target.value })} /></label>
          <label>{tr("Contract ends within, days")}{" "}<input type="number" min={1} max={365} style={{ width: "5rem" }} value={sm.contract} onChange={(e) => setSm({ ...sm, contract: e.target.value })} /></label>
          <button className="primary" disabled={!named || !(Number(sm.silent) >= 1 && Number(sm.silent) <= 60) || !(Number(sm.offer) >= 0 && Number(sm.offer) <= 30) || !(Number(sm.contract) >= 1 && Number(sm.contract) <= 365)} onClick={saveSummary}>{tr("Save")}</button>
        </div>
        <p className="muted">{trn("In use: silent after {0} day(s), offers within {1}, contracts within {2}.", d.summary.silent_days, d.summary.offer_days, d.summary.contract_days)}</p>
      </section>

      <section>
        <h2>{tr("Request urgency")}</h2>
        <p className="muted">{tr("A request with a reply-by date is shown as coming up when that date is this many days away or fewer. Overdue and due-today are always flagged. Urgency is set by a person on the request and changes no score, price or letter.")}</p>
        <div className="row">
          <label>{tr("Warn, days ahead")}{" "}<input type="number" min={0} max={30} style={{ width: "5rem" }} value={urg} onChange={(e) => setUrg(e.target.value)} data-testid="urg-days" /></label>
          <button className="primary" disabled={!named || !(Number(urg) >= 0 && Number(urg) <= 30)} onClick={saveUrgency}>{tr("Save")}</button>
        </div>
        <p className="muted">{trn("In use: {0} day(s).", d.urgency.warn_days)}</p>
      </section>

      <section data-testid="second-rules">
        <h2>{tr("Second person for risky orders")}</h2>
        <p className="muted">{tr("A purchase order that meets a rule switched on here is not created when one person approves it: a different person has to confirm it first. Every rule is off until you set it, because the limits are yours to choose. A met rule never changes a score or a price; it only asks for a second pair of eyes.")}</p>
        <div className="row">
          <label>{tr("Total above, EUR (0 = off)")}{" "}<input type="number" min={0} style={{ width: "8rem" }} value={sp.over} onChange={(e) => setSp({ ...sp, over: e.target.value })} data-testid="sp-over" /></label>
          <label>{tr("Bank account changed within, days (0 = off)")}{" "}<input type="number" min={0} max={365} style={{ width: "5rem" }} value={sp.bank} onChange={(e) => setSp({ ...sp, bank: e.target.value })} data-testid="sp-bank" /></label>
        </div>
        <div className="row">
          <label><input type="checkbox" checked={sp.newSup} onChange={(e) => setSp({ ...sp, newSup: e.target.checked })} data-testid="sp-new" />{" "}{tr("Supplier with no delivered order yet")}</label>
          <label><input type="checkbox" checked={sp.red} onChange={(e) => setSp({ ...sp, red: e.target.checked })} data-testid="sp-red" />{" "}{tr("A linked contract has an open red remark")}</label>
          <button className="primary" disabled={!named || !(Number(sp.over) >= 0) || !(Number(sp.bank) >= 0 && Number(sp.bank) <= 365)} onClick={saveSecond}>{tr("Save")}</button>
        </div>
        <p className="muted">{trn("In use: {0}.", [d.second.over_eur > 0 && tr("total above {0} EUR", d.second.over_eur), d.second.new_supplier && tr("new supplier"), d.second.bank_days > 0 && tr("bank changed within {0} day(s)", d.second.bank_days), d.second.legal_red && tr("open red remark")].filter(Boolean).join("; ") || tr("no rule is on"))}</p>
      </section>

      <section data-testid="abc-settings">
        <h2>{tr("ABC / XYZ classes")}</h2>
        <p className="muted">{tr("The Analytics page sorts the articles you bought by money (A, B, C) and by how steady the monthly quantity is (X, Y, Z). 80 / 95 and 0.5 / 1.0 are common starting values, not facts about your business: change them to what suits you. XYZ needs at least the number of months of orders given below; with less, no XYZ class is shown.")}</p>
        <div className="row">
          <label>{tr("A up to, % of spend")}{" "}<input type="number" min={1} max={99} style={{ width: "5rem" }} value={ab.a} onChange={(e) => setAb({ ...ab, a: e.target.value })} data-testid="abc-a" /></label>
          <label>{tr("B up to, %")}{" "}<input type="number" min={1} max={100} style={{ width: "5rem" }} value={ab.b} onChange={(e) => setAb({ ...ab, b: e.target.value })} /></label>
          <label>{tr("X up to variation")}{" "}<input type="number" step="0.1" min={0.1} style={{ width: "5rem" }} value={ab.x} onChange={(e) => setAb({ ...ab, x: e.target.value })} /></label>
          <label>{tr("Y up to")}{" "}<input type="number" step="0.1" min={0.1} style={{ width: "5rem" }} value={ab.y} onChange={(e) => setAb({ ...ab, y: e.target.value })} /></label>
        </div>
        <div className="row">
          <label>{tr("History, months")}{" "}<input type="number" min={1} max={60} style={{ width: "5rem" }} value={ab.win} onChange={(e) => setAb({ ...ab, win: e.target.value })} /></label>
          <label>{tr("XYZ needs at least, months")}{" "}<input type="number" min={2} max={24} style={{ width: "5rem" }} value={ab.min} onChange={(e) => setAb({ ...ab, min: e.target.value })} /></label>
          <button className="primary" disabled={!named || !(Number(ab.a) > 0 && Number(ab.a) < Number(ab.b) && Number(ab.b) <= 100) || !(Number(ab.x) > 0 && Number(ab.x) < Number(ab.y))} onClick={saveAbc}>{tr("Save")}</button>
        </div>
        <p className="muted">{trn("In use: A up to {0}%, B up to {1}%; X up to {2}, Y up to {3}; last {4} month(s), XYZ from {5} month(s).", d.abcxyz.a_pct, d.abcxyz.b_pct, d.abcxyz.x_max, d.abcxyz.y_max, d.abcxyz.window_months, d.abcxyz.min_months)}</p>
      </section>

      <section>
        <h2>{tr("Supplier re-checks")}</h2>
        <p className="muted">{tr("A sanctions screening or a beneficiary confirmation counts for this many months (a supplier can have its own period on its profile). The Re-checks list on the Suppliers tab shows what is overdue, never done, or falls due within the warning days.")}</p>
        <div className="row">
          <label>{tr("Months")}{" "}<input type="number" min={1} max={60} style={{ width: "5rem" }} value={rc.months} onChange={(e) => setRc({ ...rc, months: e.target.value })} data-testid="rc-months" /></label>
          <label>{tr("Warn, days ahead")}{" "}<input type="number" min={0} max={365} style={{ width: "5rem" }} value={rc.warn} onChange={(e) => setRc({ ...rc, warn: e.target.value })} /></label>
          <button className="primary" disabled={!named || !(Number(rc.months) >= 1 && Number(rc.months) <= 60) || !(Number(rc.warn) >= 0 && Number(rc.warn) <= 365)} onClick={saveRechecks}>{tr("Save")}</button>
        </div>
        <p className="muted">{trn("In use: {0} months, warning {1} days ahead.", d.rechecks.months, d.rechecks.warn_days)}</p>
      </section>

      <section>
        <h2>{tr("Supplier invoices")}</h2>
        <p className="muted">{tr("An invoice entered on an order is compared with the offer behind it. A difference up to this share of the order total (and of each unit price) counts as a match; quantities must match exactly. Rounding of a few cents is always allowed.")}</p>
        <div className="row">
          <label>{tr("Tolerance, %")}{" "}<input type="number" min={0} max={20} step={0.1} style={{ width: "5rem" }} value={invTol} onChange={(e) => setInvTol(e.target.value)} data-testid="inv-tol" /></label>
          <button className="primary" disabled={!named || !(Number(invTol) >= 0 && Number(invTol) <= 20) || invTol === ""} onClick={saveInvoices}>{tr("Save")}</button>
        </div>
        <p className="muted">{trn("In use: {0}%.", d.invoices.tolerance_pct)}</p>
      </section>
      <Duties />
    </>
  );
}
