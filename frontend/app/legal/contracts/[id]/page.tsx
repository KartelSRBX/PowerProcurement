"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { numLocale, tb, tr, trn } from "../../../lib/i18n";
import { api } from "../../../lib/api";
import { Cite, ROLE_LABEL, Sev, STATE_LABEL } from "../../../lib/legal";
import { usePerson } from "../../../lib/person";

const OPEN = ["open", "to_lawyer"];

export default function ContractPage() {
  const id = useParams<{ id: string }>().id;
  const router = useRouter();
  const { person } = usePerson();
  const named = person.trim().length > 1;
  const [c, setC] = useState<any>(null);
  const [err, setErr] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);
  const [preview, setPreview] = useState<any>(null);
  const [show, setShow] = useState("open");
  const [notes, setNotes] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);

  const load = useCallback(() => api(`/legal/contracts/${id}`).then(setC).catch((e) => setErr(e.message)), [id]);
  useEffect(() => { load(); }, [load]);
  useEffect(() => { if (c?.ai_allowed) api(`/legal/contracts/${id}/ai-preview`).then(setPreview).catch(() => setPreview(null)); else setPreview(null); }, [c?.ai_allowed, id]);

  const act = async (fn: () => Promise<void>) => {
    setErr(""); setNote(null); setBusy(true);
    try { await fn(); await load(); } catch (e: any) { setErr(e.message); } finally { setBusy(false); }
  };
  const decide = (fid: number, state: string) => act(async () => {
    await api(`/legal/findings/${fid}/decision`, { method: "POST", json: { state, note: notes[fid] ?? "", by: person } });
  });
  const reanalyse = () => act(async () => { await api(`/legal/contracts/${id}/analyse`, { method: "POST", json: { by: person } }); setNote({ ok: true, text: tr("Checked again. Remarks you already decided on were kept.") }); });
  const askAi = () => act(async () => {
    const r = await api<any>(`/legal/contracts/${id}/ai-review`, { method: "POST", json: { by: person } });
    setNote({ ok: true, text: tr("The AI added {0} remark{1}{2}.{3}", r.added, r.added === 1 ? "" : "s", r.dropped ? tr("; {0} dropped because the quoted words were not found in the contract", r.dropped) : "", r.note ? " " + tb(r.note) : "") });
  });
  const toggleAi = (v: boolean) => act(async () => { await api(`/legal/contracts/${id}`, { method: "PATCH", json: { by: person, values: { ai_allowed: v } } }); });
  const remove = async () => {
    if (!confirm(tr("Delete this contract and all its remarks?"))) return;
    try { await api(`/legal/contracts/${id}?by=${encodeURIComponent(person)}`, { method: "DELETE" }); router.push("/legal"); } catch (e: any) { setErr(e.message); }
  };

  if (!c) return <p>{err || tr("Loading...")}</p>;
  const f: any[] = c.findings;
  const shown = f.filter((x) => (show === "open" ? OPEN.includes(x.state) : show === "all" ? true : x.state === show));
  const s = c.summary;
  const flagged = new Set<number>(c.clauses.filter((cl: any) => cl.findings.length).map((cl: any) => cl.id));
  const facts: [string, string][] = [
    [tr("Our side"), tb(ROLE_LABEL[c.role])],
    [tr("Payment"), s.payment_days != null ? tr("{0} days", s.payment_days) : tr("not found")],
    [tr("Governing law"), s.law ? tb(s.law) : tr("not found")],
    [tr("Disputes"), s.forum ? tb(s.forum) : tr("not found")],
    ["Incoterms", s.incoterms.length ? s.incoterms.join(", ") : tr("not found")],
    [tr("Warranty"), s.warranty_months != null ? tr("{0} months", s.warranty_months) : tr("not found")],
    [tr("Renewal"), s.auto_renewal ? tr("automatic") : tr("no automatic renewal found")],
    [tr("Vienna Convention (CISG)"), s.cisg_excluded ? tr("excluded") : tr("not excluded")],
  ];

  return (
    <>
      <p><Link href="/legal">{tr("← All contracts")}</Link></p>
      <h1>{c.title} <span className="tag">{c.counterparty || tr("no other party")}</span> {c.request_id && <Link className="tag" href={`/requests/${c.request_id}`}>{trn("request {0}", c.request_id)}</Link>}</h1>
      {err && <div className="err">{err}</div>}
      {note && <div className={note.ok ? "ok-note" : "err"}>{tb(note.text)}</div>}
      {!named && <div className="muted">{tr("Enter your name at the top: every decision is recorded with it.")}</div>}

      <div className="kpis">
        <div className="kpi"><div className="v" style={{ color: c.counts.red ? "var(--bad)" : undefined }}>{c.counts.red}</div><div className="l">{tr("Open risks")}</div></div>
        <div className="kpi"><div className="v">{c.counts.yellow}</div><div className="l">{tr("Open checks")}</div></div>
        <div className="kpi"><div className="v">{c.counts.info}</div><div className="l">{tr("Open notes")}</div></div>
        <div className="kpi"><div className="v">{c.score}</div><div className="l">{tr("Score (lower is better)")}</div></div>
      </div>

      <section><h2>{tr("Key terms found")}</h2>
        <div className="facts">{facts.map(([l, v]) => <div className="fact" key={l}><div className="l">{l}</div>{v}</div>)}</div>
        <div className="row">
          <button onClick={reanalyse} disabled={!named || busy}>{tr("Check again")}</button>
          <a href={`/api/legal/contracts/${id}/report.md`}><button>{tr("Report (Markdown)")}</button></a>
          <a href={`/api/legal/contracts/${id}/report.xlsx`}><button>{tr("Report (Excel)")}</button></a>
          <button className="danger" onClick={remove} disabled={!named}>{tr("Delete")}</button>
        </div>
      </section>

      <section><h2>{tr("Remarks")}</h2>
        <div className="row">
          {[["open", "Open"], ["accepted", "Accepted"], ["dismissed", "Dismissed"], ["to_lawyer", "With the lawyer"], ["all", "All"]].map(([k, l]) =>
            <button key={k} className={show === k ? "primary" : ""} onClick={() => setShow(k)}>{tb(l)} ({k === "all" ? f.length : f.filter((x) => x.state === k).length})</button>)}
        </div>
        {shown.length === 0 && <p className="muted">{f.length === 0 ? tr("No remarks: the playbook found nothing to flag in this contract.") : tr("Nothing in this view.")}</p>}
        {shown.map((x) => <div key={x.id} className={`finding ${x.severity} ${OPEN.includes(x.state) ? "" : "done"}`}>
          <h3><Sev s={x.severity} />{tb(x.title)}{x.by === "ai" && <span className="tag acc">AI</span>}<span className="tag">{tb(STATE_LABEL[x.state])}</span></h3>
          {x.quote && <div className="quote">“{x.quote}”</div>}
          <div><b>{tr("Why it matters:")}</b> {tb(x.risk)}</div>
          <div className="ask"><b>{tr("Ask for:")}</b> {tb(x.suggest)}</div>
          <div>{x.citations.map((ct: any, i: number) => <Cite key={i} c={ct} />)}</div>
          {x.decided_by && <div className="muted">{trn("{0} by {1}{2}", tb(STATE_LABEL[x.state]), x.decided_by, x.note ? `: ${tb(x.note)}` : "")}</div>}
          <div className="row">
            <input style={{ flex: 1, minWidth: "12rem" }} placeholder={tr("note (optional)")} value={notes[x.id] ?? ""} onChange={(e) => setNotes({ ...notes, [x.id]: e.target.value })} />
            {x.state !== "accepted" && <button disabled={!named || busy} onClick={() => decide(x.id, "accepted")}>{tr("Accept the risk")}</button>}
            {x.state !== "dismissed" && <button disabled={!named || busy} onClick={() => decide(x.id, "dismissed")}>{tr("Not an issue")}</button>}
            {x.state !== "to_lawyer" && <button disabled={!named || busy} onClick={() => decide(x.id, "to_lawyer")}>{tr("Send to lawyer")}</button>}
            {x.state !== "open" && <button disabled={!named || busy} onClick={() => decide(x.id, "open")}>{tr("Reopen")}</button>}
          </div>
        </div>)}
      </section>

      <section><h2>{tr("AI reading")}</h2>
        <label className="row"><input type="checkbox" checked={c.ai_allowed} disabled={!named || busy} onChange={(e) => toggleAi(e.target.checked)} />{tr("Allow the AI to read this contract")}</label>
        {c.ai_allowed && preview && (preview.enabled
          ? <div className="row"><button className="primary" disabled={!named || busy} onClick={askAi}>{tr("Ask the AI")}</button>
            <span className="muted">{trn("Sends about {0} characters (~{1} tokens) to the AI provider", preview.chars_sent.toLocaleString(numLocale()), preview.approx_tokens.toLocaleString(numLocale()))}{preview.cut ? tr("; the rest of a long contract is cut off") : ""}{tr(". The AI only adds remarks; every quote it gives is checked against the contract text, and wrong ones are dropped.")}</span></div>
          : <p className="muted">{tr("AI is not set up (no Anthropic key in Settings), so this stays off.")}</p>)}
        {!c.ai_allowed && <p className="muted">{tr("Off. The contract text never leaves this server unless you allow it here and press the button.")}</p>}
      </section>

      <section><h2>{trn("Contract text · {0} clauses", c.clauses.length)}</h2>
        {c.clauses.map((cl: any) => <div key={cl.id} className={`clause ${flagged.has(cl.id) ? "hit" : ""}`}>
          <div className="head">{cl.heading || tr("Clause {0}", cl.position)}{cl.clause_type && cl.clause_type !== "other" && <span className="tag">{tb(cl.clause_type.replace(/_/g, " "))}</span>}
            {flagged.has(cl.id) && <span className="sev yellow">{trn("{0} remark{1}", cl.findings.length, cl.findings.length === 1 ? "" : "s")}</span>}</div>
          <div className="body-text">{cl.text}</div>
        </div>)}
      </section>
    </>
  );
}
