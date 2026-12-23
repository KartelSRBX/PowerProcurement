"use client";

import { useCallback, useEffect, useState } from "react";
import { tb, tr, trn } from "../lib/i18n";
import { api, fmtDate } from "../lib/api";
import { usePerson } from "../lib/person";

const blank = { category: "supplier portal", name: "", site_url: "", login: "", password: "", comments: "" };
const TAG: Record<string, string> = { pending: "warn", approved: "ok", rejected: "bad", used: "" };

export default function Vault() {
  const { person } = usePerson();
  const who = person.trim();
  const [tab, setTab] = useState<"entries" | "requests" | "log">("entries");
  const [cats, setCats] = useState<string[]>([]);
  const [entries, setEntries] = useState<any[]>([]);
  const [reqs, setReqs] = useState<any[]>([]);
  const [log, setLog] = useState<any[]>([]);
  const [cat, setCat] = useState("");
  const [q, setQ] = useState("");
  const [form, setForm] = useState<any>(null);  // null = closed; {id?} = add/edit
  const [asking, setAsking] = useState<number | null>(null);
  const [reason, setReason] = useState("");
  const [comment, setComment] = useState<Record<number, string>>({});
  const [secret, setSecret] = useState<{ name: string; login: string; password: string } | null>(null);
  const [err, setErr] = useState("");

  const load = useCallback(async () => {
    try {
      const [e, r, l] = await Promise.all([api<any>("/vault"), api<any[]>("/vault/requests"), api<any[]>("/vault/log")]);
      setCats(e.categories); setEntries(e.entries); setReqs(r); setLog(l); setErr("");
    } catch (x: any) { setErr(tb(x.message)); }
  }, []);
  useEffect(() => {
    if (who) api("/vault/open", { method: "POST", json: { person: who } }).catch(() => {});
    load();
  }, [who, load]);

  const run = async (fn: () => Promise<unknown>) => { setErr(""); try { await fn(); await load(); } catch (x: any) { setErr(tb(x.message)); } };
  const shown = entries.filter((e) => (!cat || e.category === cat) && (!q || `${e.name} ${e.site_url ?? ""} ${e.comments ?? ""}`.toLowerCase().includes(q.toLowerCase())));
  const nameOf = (id: number) => entries.find((e) => e.id === id)?.name ?? `#${id}`;

  const save = () => run(async () => {
    const { id, ...rest } = form;
    if (id) {
      const patch: any = { changed_by: who, category: rest.category, name: rest.name, site_url: rest.site_url || null, comments: rest.comments || null };
      if (rest.login) patch.login = rest.login;
      if (rest.password) patch.password = rest.password;
      await api(`/vault/${id}`, { method: "PATCH", json: patch });
    } else await api("/vault", { method: "POST", json: { ...rest, site_url: rest.site_url || null, comments: rest.comments || null, changed_by: who } });
    setForm(null);
  });

  const mine = reqs.filter((r) => r.requested_by.toLowerCase() === who.toLowerCase());
  const pending = reqs.filter((r) => r.status === "pending");

  return (
    <>
      <div className="warn-note">{tr("Names here are not sign-ins. The two-person approval is a process aid, not a lock: run the app on a trusted machine only. Logins and passwords are stored encrypted and are shown only after a second person approves, once, within 15 minutes.")}</div>
      {err && <div className="err">{err}</div>}
      {!who && <div className="err">{tr("Enter your name at the top to use the vault.")}</div>}
      <div className="tabs">
        <div className={`tab ${tab === "entries" ? "active" : ""}`} onClick={() => setTab("entries")}>{trn("Accesses ({0})", entries.length)}</div>
        <div className={`tab ${tab === "requests" ? "active" : ""}`} onClick={() => setTab("requests")}>{trn("Requests ({0} waiting)", pending.length)}</div>
        <div className={`tab ${tab === "log" ? "active" : ""}`} onClick={() => setTab("log")}>{tr("Log")}</div>
      </div>

      {secret && (<div className="pane" style={{ marginBottom: "1rem" }}>
          <div className="pane-h"><b>{secret.name}</b> <span className="muted">{tr("shown once; close it when done")}</span></div>
          <div className="pane-b">
            <div className="row">{trn("Login {0}", <code>{secret.login}</code>)}</div>
            <div className="row">{trn("Password {0}", <code>{secret.password}</code>)}</div>
            <button onClick={() => setSecret(null)}>{tr("Hide")}</button>
          </div>
        </div>)}

      {tab === "entries" && (<div className="pane">
          <div className="pane-h">
            <div className="row" style={{ margin: 0 }}>
              <input placeholder={tr("Search")} value={q} onChange={(e) => setQ(e.target.value)} style={{ flex: 1 }} />
              <select value={cat} onChange={(e) => setCat(e.target.value)}><option value="">{tr("all categories")}</option>{cats.map((c) => <option key={c} value={c}>{tb(c)}</option>)}</select>
              <button className="primary" disabled={!who} onClick={() => setForm({ ...blank, category: cats[0] ?? blank.category })}>{tr("+ Access")}</button>
            </div>
          </div>
          {form && (<div className="pane-b">
              <div className="row">
                <select value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })}>{cats.map((c) => <option key={c} value={c}>{tb(c)}</option>)}</select>
                <input placeholder={tr("name")} style={{ flex: 1 }} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
                <input placeholder={tr("site URL")} style={{ flex: 1 }} value={form.site_url ?? ""} onChange={(e) => setForm({ ...form, site_url: e.target.value })} />
              </div>
              <div className="row">
                <input placeholder={form.id ? tr("new login (empty = keep)") : tr("login")} autoComplete="off" style={{ flex: 1 }} value={form.login} onChange={(e) => setForm({ ...form, login: e.target.value })} />
                <input placeholder={form.id ? tr("new password (empty = keep)") : tr("password")} type="password" autoComplete="new-password" style={{ flex: 1 }} value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} />
              </div>
              <div className="row"><input placeholder={tr("comments")} style={{ flex: 1 }} value={form.comments ?? ""} onChange={(e) => setForm({ ...form, comments: e.target.value })} /></div>
              <div className="row"><button className="primary" disabled={!who || !form.name.trim() || (!form.id && (!form.login || !form.password))} onClick={save}>{tr("Save")}</button><button onClick={() => setForm(null)}>{tr("Cancel")}</button></div>
            </div>)}
          <table>
            <thead><tr><th>{tr("Name")}</th><th>{tr("Category")}</th><th>{tr("Site")}</th><th>{tr("Comments")}</th><th>{tr("Updated")}</th><th></th></tr></thead>
            <tbody>{shown.map((e) => (
              <tr key={e.id}>
                <td>{e.name}</td><td>{tb(e.category)}</td><td>{e.site_url}</td><td className="muted">{e.comments}</td>
                <td className="muted">{e.updated_by} {fmtDate(e.updated_at)}</td>
                <td style={{ whiteSpace: "nowrap" }}>
                  <button disabled={!who} onClick={() => { setAsking(e.id); setReason(""); setTab("entries"); }}>{tr("Request view")}</button>{" "}
                  <button disabled={!who} onClick={() => setForm({ ...blank, ...e, login: "", password: "" })}>{tr("Edit")}</button>{" "}
                  <button disabled={!who} onClick={() => { if (confirm(tr("Delete “{0}”?", e.name))) run(() => api(`/vault/${e.id}?changed_by=${encodeURIComponent(who)}`, { method: "DELETE" })); }}>{tr("Delete")}</button>
                </td>
              </tr>))}</tbody>
          </table>
          {shown.length === 0 && <div className="pane-b muted">{tr("No accesses stored yet.")}</div>}
          {asking !== null && (<div className="pane-b">
              <b>{trn("Request to view “{0}”", nameOf(asking))}</b>
              <div className="row">
                <input placeholder={tr("why do you need it?")} style={{ flex: 1 }} value={reason} onChange={(e) => setReason(e.target.value)} />
                <button className="primary" disabled={!reason.trim()} onClick={() => run(async () => { await api(`/vault/${asking}/requests`, { method: "POST", json: { requested_by: who, reason } }); setAsking(null); setTab("requests"); })}>{tr("Send request")}</button>
                <button onClick={() => setAsking(null)}>{tr("Cancel")}</button>
              </div>
            </div>)}
        </div>)}

      {tab === "requests" && (<div className="pane">
          <table>
            <thead><tr><th>{tr("Access")}</th><th>{tr("Requested by")}</th><th>{tr("Reason")}</th><th>{tr("Status")}</th><th></th></tr></thead>
            <tbody>{reqs.map((r) => {
              const own = r.requested_by.toLowerCase() === who.toLowerCase();
              return (
                <tr key={r.id}>
                  <td>{r.entry_name ?? nameOf(r.entry_id)}</td>
                  <td>{r.requested_by}<div className="muted">{fmtDate(r.created_at)}</div></td>
                  <td>{tb(r.reason)}</td>
                  <td><span className={`tag ${TAG[r.status]}`}>{tb(r.status)}</span>{r.decided_by && <div className="muted">{trn("by {0}{1}", r.decided_by, r.decision_comment ? `: ${r.decision_comment}` : "")}</div>}
                    {r.status === "approved" && r.approved_until && <div className="muted">{trn("valid until {0}", fmtDate(r.approved_until))}</div>}</td>
                  <td style={{ whiteSpace: "nowrap" }}>
                    {r.status === "pending" && !own && (<>
                      <input placeholder={tr("comment")} style={{ width: "9rem" }} value={comment[r.id] ?? ""} onChange={(e) => setComment({ ...comment, [r.id]: e.target.value })} />{" "}
                      <button className="primary" disabled={!who} onClick={() => run(() => api(`/vault/requests/${r.id}/decide`, { method: "POST", json: { decided_by: who, approve: true, comment: comment[r.id] ?? "" } }))}>{tr("Approve")}</button>{" "}
                      <button disabled={!who} onClick={() => run(() => api(`/vault/requests/${r.id}/decide`, { method: "POST", json: { decided_by: who, approve: false, comment: comment[r.id] ?? "" } }))}>{tr("Reject")}</button></>)}
                    {r.status === "pending" && own && <span className="muted">{tr("another person must decide")}</span>}
                    {r.status === "approved" && own && (<button className="primary" onClick={() => run(async () => { const x = await api<any>(`/vault/requests/${r.id}/reveal`, { method: "POST", json: { person: who } }); setSecret({ name: x.entry.name, login: x.login, password: x.password }); })}>{tr("Show once")}</button>)}
                  </td>
                </tr>);
            })}</tbody>
          </table>
          {reqs.length === 0 && <div className="pane-b muted">{tr("No requests.")}</div>}
          {mine.length > 0 && <div className="pane-b muted">{trn("You have {0} request(s).", mine.length)}</div>}
        </div>)}

      {tab === "log" && (<div className="pane">
          <table>
            <thead><tr><th>{tr("When")}</th><th>{tr("Person")}</th><th>{tr("Event")}</th><th>{tr("Access")}</th><th>{tr("Detail")}</th></tr></thead>
            <tbody>{log.map((l) => (
              <tr key={l.id}><td className="muted">{fmtDate(l.at)}</td><td>{l.person}</td><td>{tb(l.event)}</td><td>{l.entry_id ? nameOf(l.entry_id) : ""}</td><td className="muted">{tb(l.detail)}</td></tr>))}</tbody>
          </table>
        </div>)}
    </>
  );
}
