"use client";

import { useEffect, useState } from "react";
import { tb, tr, trn, day } from "./lib/i18n";
import { api } from "./lib/api";
import { usePerson } from "./lib/person";
import { InvoiceMismatches } from "./components/InvoiceMismatches";
import { Overdue } from "./components/Overdue";
import { UrgentBoard } from "./components/Urgency";

type Req = { id: number; status: string; sender: string; subject: string; urgent?: boolean; respond_by?: string | null };

const DEMO_ITEMS = "500 x STM32F407VGT6 microcontroller\n2000 x 100nF 0603 capacitors";

export default function Home() {
  const [reqs, setReqs] = useState<Req[]>([]);
  const [health, setHealth] = useState<any>(null);
  const [err, setErr] = useState("");
  const { person: name } = usePerson();
  const [f, setF] = useState({ sender: "buyer@customer.example", subject: "RFQ", items: DEMO_ITEMS, category: "electronics", language: "en", needed_by: "" });

  const load = () => api<Req[]>("/requests").then(setReqs).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
    api("/health/ready").then(setHealth).catch(() => setHealth(null));
  }, []);

  async function create() {
    setErr("");
    try {
      const items = f.items.split("\n").filter(Boolean).map((line) => {
        const m = line.match(/^\s*(\d+(?:[.,]\d+)?)\s*[x×]\s*(.+)$/i);
        return m ? { description: m[2].trim(), quantity: Number(m[1].replace(",", ".")) } : { description: line.trim(), quantity: null };
      });
      const r = await api("/requests/manual", { method: "POST", json: {
        sender: f.sender, subject: f.subject, body: f.items, confirmed_by: name,
        parsed: { is_request: true, language: f.language, category: f.category, items, needed_by: f.needed_by || null, confidence: 1 },
      } });
      location.href = `/requests/${r.id}`;
    } catch (e: any) { setErr(e.message); }
  }

  return (
    <>
      <h1>{tr("Requests")}</h1>
      <p className="muted">{tr("Backend:")}{" "}{health ? tr("up · AI: {0} · mail: {1}", health.ai_provider, health.mail_mode) : tr("unreachable")}</p>
      {err && <div className="err">{err}</div>}
      <UrgentBoard />
      <Overdue />
      <InvoiceMismatches />
      <section>
        <h2>{tr("New request (entered by a person; email parsing needs an AI key)")}</h2>
        <div className="row"><input value={f.sender} onChange={(e) => setF({ ...f, sender: e.target.value })} />
          <input value={f.subject} onChange={(e) => setF({ ...f, subject: e.target.value })} /></div>
        <textarea value={f.items} onChange={(e) => setF({ ...f, items: e.target.value })} />
        <div className="row">
          <select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}><option>{tr("electronics")}</option><option>{tr("it_hardware")}</option><option>{tr("other")}</option></select>
          <select value={f.language} onChange={(e) => setF({ ...f, language: e.target.value })}><option value="en">{tr("Customer language: en")}</option><option value="sr">{tr("Customer language: sr")}</option></select>
          <label>{tr("Needed by")}{" "}<input type="date" value={f.needed_by} onChange={(e) => setF({ ...f, needed_by: e.target.value })} /></label>
          <button className="primary" disabled={!name.trim()} onClick={create}>{tr("Create request")}</button>
        </div>
      </section>
      <section>
        <table>
          <thead><tr><th>#</th><th>{tr("Customer")}</th><th>{tr("Subject")}</th><th>{tr("Status")}</th></tr></thead>
          <tbody>{reqs.map((r) => (
            <tr key={r.id}><td><a href={`/requests/${r.id}`}>{r.id}</a></td><td>{r.sender}</td><td>{r.subject}</td><td><span className="tag">{tb(r.status)}</span> {r.urgent && <span className="tag bad">{tr("urgent")}</span>} {r.respond_by && <span className="muted">{trn("reply by {0}", day(r.respond_by))}</span>}</td></tr>
          ))}</tbody>
        </table>
        {reqs.length === 0 && <p className="muted">{tr("No requests yet.")}</p>}
      </section>
    </>
  );
}
