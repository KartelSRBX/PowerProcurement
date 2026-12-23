"use client";

import { useEffect, useState } from "react";
import { dateLocale, tb, tr, trn } from "../lib/i18n";
import { api } from "../lib/api";

const TAG: Record<string, string> = { overdue: "bad", due: "warn", signed: "ok", not_covered: "", not_set: "" };
const WORD: Record<string, string> = { overdue: "no contract, deadline passed", due: "no contract yet", signed: "contract in place", not_covered: "not covered", not_set: "not decided" };

const day = (iso: string) => new Date(iso + "T00:00:00").toLocaleDateString(dateLocale(), { day: "numeric", month: "numeric", year: "numeric" }).replace(/\.$/, "");

/** Suppliers the law on trade practices covers, and which of them still have no written contract. */
export function WrittenContractList({ onOpen }: { onOpen: (id: number) => void }) {
  const [v, setV] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api<any>("/suppliers/written-contracts").then(setV).catch((e) => setErr(e.message)); }, []);
  if (!v) return <div className="muted">{err || tr("Loading...")}</div>;
  const c = v.counts;
  return (
    <section data-testid="written-contracts">
      <h2>{trn("Written contracts by {0}", day(v.deadline))}</h2>
      <p className="muted">{tr("From 2027 the law on trade practices asks for a written contract with every supplier of food, agricultural products, household chemicals, paper goods, cosmetics and diapers by 31 March. Later is allowed with a new supplier. This is a reminder, not legal advice; the source is under Checklists.")}</p>
      <div className="kpis">
        {([["without a contract", c.overdue + c.due], ["contract in place", c.signed], ["not decided", c.not_set]] as const).map(([l, n]) => (
          <div className="kpi" key={l}><div className="v" style={{ fontSize: "1.2rem" }}>{n}</div><div className="l">{tb(l)}</div></div>))}
      </div>
      {v.items.length === 0 ? <div className="muted">{tr("No supplier is marked as covered yet. Open a supplier and choose under “Written contract”.")}</div>
        : <table><thead><tr><th>{tr("Supplier")}</th><th>{tr("Written contract")}</th><th>{tr("Signed")}</th><th>{tr("Ends")}</th></tr></thead><tbody>
          {v.items.map((i: any) => (
            <tr key={i.supplier_id} className="click" onClick={() => onOpen(i.supplier_id)}>
              <td>{i.name} <span className="tag">{i.country}</span></td><td><span className={`tag ${TAG[i.state]}`}>{tb(WORD[i.state])}</span></td>
              <td>{i.signed_on ? day(i.signed_on) : "–"}</td><td>{i.ends_on ? day(i.ends_on) : i.signed_on ? tr("no end date") : "–"}</td>
            </tr>))}
        </tbody></table>}
    </section>
  );
}

export function WrittenContractPanel({ d, person, run }: { d: any; person: string; run: (fn: () => Promise<unknown>, reopen?: number) => Promise<void> }) {
  const w = d.written_contract;
  const [f, setF] = useState({ covered: "", signed_on: "", ends_on: "" });
  useEffect(() => { setF({ covered: w.covered == null ? "" : w.covered ? "yes" : "no", signed_on: w.signed_on ?? "", ends_on: w.ends_on ?? "" }); }, [w]);
  const save = () => run(() => api(`/suppliers/${d.id}/written-contract`, { method: "PUT", json: {
    covered: f.covered === "" ? null : f.covered === "yes", signed_on: f.signed_on || null, ends_on: f.ends_on || null, changed_by: person } }), d.id);
  return (
    <section data-testid="written-contract">
      <h2 style={{ marginTop: "1rem" }}>{tr("Written contract")}{" "}<span className={`tag ${TAG[w.state]}`}>{tb(WORD[w.state])}</span></h2>
      <div className="muted">{tr("Law on trade practices: food, agricultural products, household chemicals, paper goods, cosmetics, diapers.")}{w.state === "due" && <>{" "}{trn("Due by {0}.", day(w.deadline))}</>}</div>
      <div className="row">
        <label>{tr("This supplier is")}{" "}<select value={f.covered} onChange={(e) => setF({ ...f, covered: e.target.value })}><option value="">{tr("not decided")}</option><option value="yes">{tr("covered by the law")}</option><option value="no">{tr("not covered")}</option></select></label>
        <label>{tr("Signed")}{" "}<input type="date" value={f.signed_on} onChange={(e) => setF({ ...f, signed_on: e.target.value })} /></label>
        <label>{tr("Ends (empty: no end date)")}{" "}<input type="date" value={f.ends_on} onChange={(e) => setF({ ...f, ends_on: e.target.value })} /></label>
        <button disabled={!person.trim()} onClick={save}>{tr("Save")}</button>
      </div>
    </section>
  );
}
