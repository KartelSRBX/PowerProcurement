"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { dateLocale, tb, tr, trn } from "../lib/i18n";
import { api } from "../lib/api";

/** Orders whose promised date has passed. The question to each supplier is only prepared here: a person approves it in Approvals. */
export function Overdue() {
  const [rows, setRows] = useState<any[] | null>(null);
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const load = useCallback(() => api<any[]>("/orders/overdue").then(setRows).catch(() => setRows(null)), []);
  useEffect(() => { load(); }, [load]);
  if (!rows || rows.length === 0) return null;

  async function ask(id?: number) {
    setNote(null);
    try {
      if (id) { await api(`/orders/${id}/delay-question`, { method: "POST" }); setNote({ ok: true, text: tr("The question is ready in Approvals.") }); }
      else {
        const r = await api<any>("/orders/overdue/questions", { method: "POST" });
        setNote({ ok: true, text: tr("{0} question(s) are ready in Approvals{1}.", r.letters.length, r.skipped.length ? tr("; {0} order(s) already have one", r.skipped.length) : "") });
      }
      await load();
    } catch (e: any) { setNote({ ok: false, text: e.message }); }
  }
  const waiting = rows.filter((r) => r.question === "none").length;
  return (
    <section data-testid="overdue">
      <h2>{tr("Overdue deliveries")}{" "}<span className="tag bad">{rows.length}</span></h2>
      <p className="muted">{tr("The promised date has passed and the order is neither delivered nor cancelled. A question to the supplier is prepared for you and waits in Approvals; nothing is sent until a person approves it.")}</p>
      <table><thead><tr><th>{tr("Order")}</th><th>{tr("Supplier")}</th><th>{tr("Promised")}</th><th>{tr("Late")}</th><th>{tr("Status")}</th><th>{tr("Question")}</th><th></th></tr></thead><tbody>
        {rows.map((r) => <tr key={r.order_id}>
          <td><Link href={`/requests/${r.request_id}`}>{trn("PO #{0}", r.order_id)}</Link></td><td>{r.supplier}</td>
          <td>{new Date(r.promised_date + "T00:00:00").toLocaleDateString(dateLocale())}</td>
          <td><span className="tag bad">{trn("{0} day(s)", r.overdue_days)}</span></td><td className="muted">{tb(r.status_label)}</td>
          <td>{r.question === "waiting" ? <Link href="/approvals">{tr("waits for approval")}</Link> : r.question === "sent" ? <span className="muted">{trn("asked {0}", r.last_asked)}</span> : <span className="muted">{tr("not asked")}</span>}</td>
          <td>{r.question === "none" && <button onClick={() => ask(r.order_id)}>{tr("Prepare question")}</button>}</td></tr>)}</tbody></table>
      <div className="row"><button className="primary" disabled={waiting === 0} onClick={() => ask()}>{trn("Prepare questions for all ({0})", waiting)}</button></div>
      {note && <div className={note.ok ? "ok-note" : "err"}>{tb(note.text)}</div>}
    </section>
  );
}
