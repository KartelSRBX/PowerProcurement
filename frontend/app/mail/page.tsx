"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import { tb, tr, trn } from "../lib/i18n";
import { api, fmtDate } from "../lib/api";
import { usePerson } from "../lib/person";
import { useDemo } from "../lib/mail";

const STATUS: Record<string, [string, string]> = {
  unparsed: ["unparsed", "warn"], needs_review: ["needs review", "warn"], parsed: ["parsed by AI", "acc"],
  confirmed: ["request confirmed", "ok"], not_request: ["not a request", ""], draft: ["draft", "warn"],
  sent: ["sent", "ok"], rejected: ["rejected", "bad"], supplier: ["supplier answer", "ok"], unattached: ["unattached", "warn"],
};
const KIND: Record<string, string> = { rfq: "supplier RFQ", quote: "customer quote", po: "purchase order", email: "customer email", followup: "supplier follow-up", reminder: "customer reminder", confirmation: "order confirmation", delivery: "delivery question", delay: "delay question", invoice: "invoice request" };

const tag = (s: string) => { const [t, c] = STATUS[s] ?? [s, ""]; return <span className={`tag ${c}`}>{tb(t)}</span>; };

// Draft only: pulls "500 pcs X" or "X - 500 pcs" lines out of the text so a person starts from
// something. Not AI; the person checks and edits every line.
const UNIT = "(?:pcs|pc|pieces|kom|ком|комада|шт|x|×)";
function guessItems(body: string): string {
  const out: string[] = [];
  const qty = (n: string) => n.replace(/[.,](?=\d{3}\b)/g, "").replace(",", ".");
  for (const raw of body.split("\n")) {
    const line = raw.replace(/^\s*[-*•]\s*/, "").trim();
    const a = line.match(new RegExp(`^(\\d[\\d.,]*)\\s*${UNIT}\\.?\\s+(.+)$`, "i"));
    const b = line.match(new RegExp(`^(.+?)\\s*(?:[-–:]|\\s${UNIT})\\s*(\\d[\\d.,]*)\\s*${UNIT}\\.?$`, "i"));
    if (a) out.push(`${qty(a[1])} x ${a[2].trim()}`);
    else if (b) out.push(`${qty(b[2])} x ${b[1].trim()}`);
  }
  return out.join("\n");
}

function RequestFromMail({ mail, onDone }: { mail: any; onDone: () => void }) {
  const { person } = usePerson();
  const [items, setItems] = useState(() => guessItems(mail.body));
  const [category, setCategory] = useState("electronics");
  const [language, setLanguage] = useState("en");
  const [neededBy, setNeededBy] = useState("");
  const [err, setErr] = useState("");
  const [ai, setAi] = useState<string>("mock");
  const [parsed, setParsed] = useState<any>(null);
  useEffect(() => { api<any>("/config").then((c) => setAi(c.ai_provider)).catch(() => {}); }, []);
  async function parseWithAi() {
    setErr("");
    try {
      const r = await api<any>("/requests/intake", { method: "POST", json: {
        message_id: mail.message_id, sender: mail.counterparty, subject: mail.subject, body: mail.body, received_at: mail.at,
      } });
      setParsed(r); onDone();
    } catch (e: any) { setErr(e.message); }
  }
  async function create() {
    setErr("");
    try {
      const parsedItems = items.split("\n").filter(Boolean).map((line) => {
        const m = line.match(/^\s*(\d+(?:[.,]\d+)?)\s*[x×]\s*(.+)$/i);
        return m ? { description: m[2].trim(), quantity: Number(m[1].replace(",", ".")) } : { description: line.trim(), quantity: null };
      });
      await api("/requests/manual", { method: "POST", json: {
        sender: mail.counterparty, subject: mail.subject, body: mail.body, message_id: mail.message_id, confirmed_by: person,
        parsed: { is_request: true, language, category, items: parsedItems, needed_by: neededBy || null, confidence: 1 },
      } });
      onDone();
    } catch (e: any) { setErr(e.message); }
  }
  return (
    <div className="letter">
      <b>{tr("Create a request from this email")}</b>
      {ai === "anthropic" ? (<div className="row">
          <button className="primary" onClick={parseWithAi} disabled={!!parsed}>{tr("Parse with AI")}</button>
          <span className="muted">{tr("Sends this email’s text to the Claude API (billed to your key). A person still confirms the result.")}</span>
        </div>) : (<p className="muted">{tr("AI parsing is off.")}{" "}<Link href="/settings">{tr("Add your API key in Settings")}</Link>{" "}{tr("to turn it on. Until then the item list is drafted by a simple text rule (not AI): check and fix it, one item per line, like “500 x name”.")}</p>)}
      {parsed && (<p>{tr("AI read this as")}{" "}{parsed.parsed?.is_request === false ? tr("not a request") : tr("{0} item(s)", parsed.parsed?.items?.length ?? 0)}{trn(", confidence {0}%.", Math.round((parsed.confidence ?? 0) * 100))}{" "}<Link href={`/requests/${parsed.id}`}>{trn("Open request #{0} to review and confirm", parsed.id)}</Link></p>)}
      <textarea value={items} onChange={(e) => setItems(e.target.value)} placeholder={tr("500 x STM32F407VGT6")} />
      <div className="row">
        <select value={category} onChange={(e) => setCategory(e.target.value)}><option value="electronics">{tr("electronics")}</option><option value="it_hardware">{tr("IT-hardware")}</option><option value="other">{tr("other")}</option></select>
        <select value={language} onChange={(e) => setLanguage(e.target.value)}><option value="en">{tr("customer language: en")}</option><option value="sr">{tr("customer language: sr")}</option></select>
        <label>{tr("needed by")}{" "}<input type="date" value={neededBy} onChange={(e) => setNeededBy(e.target.value)} /></label>
        <button className="primary" disabled={!person.trim() || !items.trim()} onClick={create}>{tr("Confirm as request")}</button>
      </div>
      {!person.trim() && <div className="muted">{tr("Enter your name at the top: a person confirms the request.")}</div>}
      {err && <div className="err">{err}</div>}
    </div>
  );
}

/** A supplier's mail: where it was filed and why, and for doubtful ones a way to say where it belongs. */
function SupplierMail({ mail, onDone }: { mail: any; onDone: () => void }) {
  const { person } = usePerson();
  const [cands, setCands] = useState<any[]>([]);
  const [pick, setPick] = useState("");
  const [err, setErr] = useState("");
  useEffect(() => {
    if (mail.status !== "unattached") return;
    api<any[]>("/mail/unattached").then((l) => setCands(l.find((x) => x.id === mail.id)?.candidates ?? [])).catch(() => {});
  }, [mail.id, mail.status]);
  async function act(path: string, json: unknown) {
    setErr("");
    try { await api(`/mail/${mail.id}/${path}`, { method: "POST", json }); onDone(); } catch (e: any) { setErr(e.message); }
  }
  const named = person.trim().length > 1;
  return (
    <div className="letter">
      {mail.status === "supplier"
        ? <><b>{trn("Answer to request #{0}", mail.route_request_id)}</b> <span className="muted">{tb(mail.route_reason)}</span>
          <div className="row"><Link href={`/requests/${mail.route_request_id}`}><button>{tr("Open the request")}</button></Link></div></>
        : <><b>{tr("This looks like a supplier's mail, but it is not clear which request it answers.")}</b>
          <div className="muted">{tb(mail.route_reason)}</div>
          <div className="row">
            <select value={pick} onChange={(e) => setPick(e.target.value)}>
              <option value="">{tr("Which request and supplier?")}</option>
              {cands.map((c) => <option key={`${c.request_id}-${c.supplier_id}`} value={`${c.request_id}:${c.supplier_id}`}>{trn("Request #{0} · {1}", c.request_id, c.supplier)}</option>)}
            </select>
            <button className="primary" disabled={!named || !pick} onClick={() => { const [r, s] = pick.split(":").map(Number); act("attach", { request_id: r, supplier_id: s, by: person }); }}>{tr("Attach")}</button>
            <button disabled={!named} onClick={() => act("not-supplier", { by: person })}>{tr("Not a supplier answer")}</button>
          </div>
          {cands.length === 0 && <div className="muted">{tr("No request is waiting for a supplier answer.")}</div>}
          {!named && <div className="muted">{tr("Enter your name at the top: a person decides where it belongs.")}</div>}</>}
      {err && <div className="err">{err}</div>}
    </div>
  );
}

export default function MailPage() {
  const [folder, setFolder] = useState<"all" | "in" | "out">("all");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<any[]>([]);
  const [all, setAll] = useState<any[]>([]);
  const [sel, setSel] = useState<string | null>(null);
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const [list, everything] = await Promise.all([api<any[]>(`/mail?folder=${folder}&q=${encodeURIComponent(q)}`), api<any[]>("/mail")]);
      setRows(list); setAll(everything); setErr("");
    } catch (e: any) { setErr(e.message); }
  }, [folder, q]);
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t); }, [load]);

  const counts = useMemo(() => ({ all: all.length, in: all.filter((m) => m.direction === "in").length, out: all.filter((m) => m.direction === "out").length }), [all]);
  const cur = rows.find((m) => m.key === sel) ?? null;

  const isDemo = useDemo();
  async function demo() { await api("/mail/demo-load", { method: "POST", json: {} }); load(); }
  const [aiOn, setAiOn] = useState(false);
  const [parseNote, setParseNote] = useState("");
  useEffect(() => { api<any>("/config").then((c) => setAiOn(c.ai_provider === "anthropic")).catch(() => {}); }, []);
  async function parseAll() {
    setParseNote("Reading...");
    try {
      const r = await api<any>("/mail/parse-all", { method: "POST", json: { limit: 20 } });
      setParseNote(tr("Read {0} email(s): {1} parsed, {2} need your review, {3} not requests{4}{5}.", r.parsed + r.needs_review + r.not_request, r.parsed, r.needs_review, r.not_request, r.failed ? tr(", {0} failed", r.failed) : "", r.left ? tr("; {0} more waiting, press again", r.left) : ""));
      load();
    } catch (e: any) { setParseNote(e.message); }
  }

  return (
    <>
      {err && <div className="err">{err}</div>}
      <div className="split mail">
        <div className="pane"><div className="pane-b">
          {([["all", "All"], ["in", "Inbox"], ["out", "Sent"]] as const).map(([k, l]) => (
            <div key={k} className={`folder ${folder === k ? "active" : ""}`} onClick={() => setFolder(k)}><span>{tb(l)}</span><span className="muted">{counts[k]}</span></div>
          ))}
          <div className="muted" style={{ marginTop: "1rem" }}>{tr("Outgoing emails are created only after a person approves.")}</div>
          {isDemo && <button style={{ marginTop: ".8rem", width: "100%" }} onClick={demo}>{tr("Load 16 demo emails")}</button>}
          <button style={{ marginTop: ".5rem", width: "100%" }} onClick={parseAll} disabled={!aiOn} title={aiOn ? "" : tr("Add an API key in Settings")}>{tr("Parse all with AI")}</button>
          {!aiOn && <div className="muted" style={{ marginTop: ".3rem" }}><Link href="/settings">{tr("Add a key")}</Link>{" "}{tr("to read the whole inbox at once.")}</div>}
          {parseNote && <div className="muted" style={{ marginTop: ".3rem" }}>{parseNote}</div>}
        </div></div>

        <div className="pane">
          <div className="pane-h"><input style={{ width: "100%" }} placeholder={tr("Search sender, subject, text")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
          {rows.map((m) => (
            <div key={m.key} className={`msg ${m.key === sel ? "sel" : ""}`} onClick={() => setSel(m.key)}>
              <div className="s">{m.direction === "out" ? "→ " : ""}{m.subject}</div>
              <div className="f">{m.counterparty}</div>
              <div className="row" style={{ margin: ".2rem 0 0" }}>{tag(m.status)}<span className="muted">{fmtDate(m.at)}</span></div>
            </div>
          ))}
          {rows.length === 0 && <div className="pane-b muted">{isDemo ? tr("No emails. Click “Load 16 demo emails” or create a request on the “Requests” tab.") : tr("No emails yet. Connect the mailbox (see Settings) or create a request on the “Requests” tab.")}</div>}
        </div>

        <div className="pane">
          {!cur && <div className="pane-b muted">{tr("Pick an email on the left.")}</div>}
          {cur && (<>
              <div className="pane-h">
                <div style={{ fontWeight: 700 }}>{cur.subject}</div>
                <div className="muted">{cur.direction === "in" ? tr("From") : tr("To")}: {cur.counterparty} · {fmtDate(cur.at)}</div>
                <div className="row" style={{ marginBottom: 0 }}><span className="tag acc">{tb(KIND[cur.kind])}</span>{tag(cur.status)}{cur.approved_by && <span className="tag">{trn("approved by: {0}", cur.approved_by)}</span>}{cur.source && <span className="tag">{trn("source: {0}", cur.source)}</span>}</div>
              </div>
              <div className="pane-b">
                <pre className="body-text">{cur.body}</pre>
                {cur.direction === "in" && cur.request && (<div className="letter">{trn("{0} · {1} items · {2} · language {3} · confidence {4}% · {5}", <b>{trn("Request #{0}", cur.request.request_id)}</b>, cur.request.items, tb(cur.request.category), cur.request.language, Math.round((cur.request.confidence ?? 0) * 100), cur.request.model)}<div className="row"><Link href={`/requests/${cur.request.request_id}`}><button>{tr("Open pipeline")}</button></Link><Link href={`/articles?request=${cur.request.request_id}`}><button>{tr("Match articles")}</button></Link><Link href={`/quote?request=${cur.request.request_id}`}><button>{tr("To the offer")}</button></Link></div>
                  </div>)}
                {cur.direction === "in" && !cur.request && (cur.status === "supplier" || cur.status === "unattached")
                  && <SupplierMail key={cur.key} mail={cur} onDone={load} />}
                {cur.direction === "in" && !cur.request && cur.status !== "supplier" && cur.status !== "unattached" && <RequestFromMail key={cur.key} mail={cur} onDone={load} />}
                {cur.direction === "out" && cur.request && <div className="row"><Link href={`/requests/${cur.request.request_id}`}><button>{trn("Request #{0}", cur.request.request_id)}</button></Link></div>}
              </div>
            </>)}
        </div>
      </div>
    </>
  );
}
