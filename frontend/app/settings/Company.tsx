"use client";

import { useEffect, useState } from "react";
import { api } from "../lib/api";

const FIELD: Record<string, string> = { name: "company name", address: "address" };

/** The company that letters and quote PDFs come from. */
export function CompanyPanel({ d, person, run, saved }: { d: any; person: string; run: (fn: () => Promise<void>) => Promise<void>; saved: (s: any, text: string) => void }) {
  const [c, setC] = useState<any>(d.company);
  useEffect(() => { setC(d.company); }, [d.company]);
  const set = (k: string, v: unknown) => setC({ ...c, [k]: v });
  const save = () => run(async () => {
    const { pdf_missing: _missing, ...fields } = c;
    saved(await api<any>("/settings/company", { method: "PUT", json: { changed_by: person, ...fields } }), "Company details saved.");
  });
  const missing: string[] = d.company.pdf_missing;
  return (
    <section data-testid="company">
      <h2>Your company</h2>
      <p className="muted">Letters are signed with this name, and the quote PDF carries these details. A quote PDF needs the name, the address and the PIB.</p>
      <div className="row">
        <label>Company name <input value={c.name} onChange={(e) => set("name", e.target.value)} style={{ minWidth: "18rem" }} data-testid="co-name" /></label>
        <label>Address <input value={c.address} onChange={(e) => set("address", e.target.value)} style={{ minWidth: "20rem" }} data-testid="co-address" /></label>
      </div>
      <div className="row">
        <label>PIB (tax number) <input value={c.pib} onChange={(e) => set("pib", e.target.value)} style={{ width: "8rem" }} data-testid="co-pib" /></label>
        <label>Registration number (MB) <input value={c.mb} onChange={(e) => set("mb", e.target.value)} style={{ width: "7rem" }} /></label>
        <label>Bank account <input value={c.account} onChange={(e) => set("account", e.target.value)} style={{ width: "14rem" }} /></label>
      </div>
      <div className="row">
        <label>Email on the quote <input value={c.email} onChange={(e) => set("email", e.target.value)} style={{ width: "14rem" }} /></label>
        <label>Phone <input value={c.phone} onChange={(e) => set("phone", e.target.value)} style={{ width: "10rem" }} /></label>
        <label><input type="checkbox" checked={c.vat_payer} onChange={(e) => set("vat_payer", e.target.checked)} data-testid="co-vat" /> The company charges VAT (PDV)</label>
        <button className="primary" disabled={!person.trim()} onClick={save} data-testid="co-save">Save</button>
      </div>
      <p className="muted">
        {missing.length ? <>The quote PDF is off. Still missing: {missing.map((m, i) => <span key={m}>{i > 0 && ", "}{FIELD[m] ?? m}</span>)}.</> : "The quote PDF is on: it is attached to every quote you approve."}{" "}
        {d.company.vat_payer ? "New quotes get the 20% rate; you can change it on each quote before approval." : "Quotes state that no VAT is charged."}
      </p>
    </section>
  );
}

/** How mail leaves the system. Real sending can only be switched on in the server's .env file, not here. */
export function MailPanel({ d, person }: { d: any; person: string }) {
  const [to, setTo] = useState("");
  const [res, setRes] = useState<{ ok: boolean; detail: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const m = d.mail;
  async function test() {
    setBusy(true); setRes(null);
    try { setRes(await api<any>("/settings/mail/test", { method: "POST", json: { changed_by: person, to } })); } catch (e: any) { setRes({ ok: false, detail: e.message }); }
    setBusy(false);
  }
  return (
    <section data-testid="mail-settings">
      <h2>Outgoing mail</h2>
      <p className="muted">Letters leave only after a person approves them. Real sending is switched on in the server's .env file, not in the browser, so nobody turns it on by accident.</p>
      <table><tbody>
        <tr><td>Mode</td><td>{m.real ? <span className="tag ok">real recipients</span> : <span className="tag warn">demo: everything goes to Mailpit</span>}</td></tr>
        <tr><td>Server</td><td>{m.host}:{m.port} · {m.security === "none" ? "no encryption" : m.security.toUpperCase()} · {m.login ? "with login" : "no login"}</td></tr>
        <tr><td>Sender</td><td>{m.from}</td></tr>
        {m.real && <tr><td>Allowed recipients</td><td>{m.allowed.includes("*") ? "anyone" : m.allowed.join(", ") || "nobody yet"}</td></tr>}
      </tbody></table>
      {m.problem && <div className="err">{m.problem}</div>}
      <div className="row">
        <label>Send a test letter to <input type="email" value={to} onChange={(e) => setTo(e.target.value)} placeholder="you@company.rs" style={{ minWidth: "16rem" }} data-testid="mail-to" /></label>
        <button disabled={busy || !person.trim() || !to.includes("@")} onClick={test} data-testid="mail-test">{busy ? "Sending..." : "Send"}</button>
      </div>
      {res && <div className={res.ok ? "ok-note" : "err"} data-testid="mail-result">{res.detail}</div>}
    </section>
  );
}
