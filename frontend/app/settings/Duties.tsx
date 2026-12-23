"use client";

import { useCallback, useEffect, useState } from "react";
import { numLocale, tb, tr, trn, day } from "../lib/i18n";
import { api, fmtDate } from "../lib/api";
import { usePerson } from "../lib/person";

const pct = (v: unknown) => (typeof v === "number" ? `${v.toLocaleString(numLocale(), { maximumFractionDigits: 2 })}%` : String(v ?? "-"));

/** Customs tariff registry: what was loaded and from where, a search by code or words, the rates for one code. */
export function Duties() {
  const { person } = usePerson();
  const named = person.trim().length > 0;
  const [sum, setSum] = useState<any>(null);
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<any[] | null>(null);
  const [open, setOpen] = useState<any>(null);
  const [origin, setOrigin] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [source, setSource] = useState("");
  const [rateDate, setRateDate] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string } | null>(null);

  const [age, setAge] = useState("");
  const loadSummary = useCallback(() => api<any>("/duties/summary").then((d) => { setSum(d); setAge(String(d.freshness?.max_age_days ?? "")); }).catch(() => setSum(null)), []);
  async function saveAge() {
    setNote(null);
    try {
      const d = await api<any>("/duties/settings", { method: "PUT", json: { changed_by: person, max_age_days: Number(age) } });
      setSum(d); setAge(String(d.freshness?.max_age_days ?? age));
      setNote({ ok: true, text: tr("Saved: calculations warn when the tariff’s rates are older than {0} days.", age) });
    } catch (e: any) { setNote({ ok: false, text: e.message }); }
  }
  useEffect(() => { loadSummary(); }, [loadSummary]);
  useEffect(() => {
    if (!q.trim()) { setRows(null); return; }
    const t = setTimeout(() => api<any[]>(`/duties/search?q=${encodeURIComponent(q)}&limit=40`).then(setRows).catch(() => setRows([])), 250);
    return () => clearTimeout(t);
  }, [q, sum]);
  const show = useCallback((code: string, o: string) =>
    api<any>(`/duties/${code}${o ? `?origin=${encodeURIComponent(o)}` : ""}`).then(setOpen).catch((e) => setNote({ ok: false, text: e.message })), []);
  useEffect(() => { if (open) show(open.code, origin); }, [origin]); // eslint-disable-line react-hooks/exhaustive-deps

  async function upload() {
    if (!file) return;
    setNote(null);
    try {
      const b64: string = await new Promise((ok, no) => {
        const fr = new FileReader();
        fr.onload = () => ok(String(fr.result).split(",")[1] ?? "");
        fr.onerror = () => no(new Error(tr("the file could not be read in the browser")));
        fr.readAsDataURL(file);
      });
      const r = await api<any>("/duties/import/csv", { method: "POST", json: { content_base64: b64, source, rate_date: rateDate || null, imported_by: person } });
      setNote({ ok: true, text: tr("Loaded {0} tariff lines; {1} need a look. The earlier registry was replaced.", r.rows, r.to_check) });
      setFile(null); setSum(r); setOpen(null);
    } catch (e: any) { setNote({ ok: false, text: e.message }); }
  }

  return (
    <section>
      <h2>{tr("Customs duties")}</h2>
      <p className="muted">{tr("The registry holds the lines of an official customs tariff as printed: the general duty and the rates under trade agreements. Nothing is typed in from memory. A preferential rate needs proof of origin, so it is shown beside the general rate and never chosen for you.")}</p>
      {sum && sum.rows > 0
        ? <p>{trn("{0} lines · {1}{2} · loaded by {3} on {4} · {5} lines need a look (a sub-case, a table reference or a specific duty)", <b>{sum.rows.toLocaleString(numLocale())}</b>, sum.source, sum.rate_date ? ` ${tr("· rates from {0}", sum.rate_date)}` : "", sum.imported_by, fmtDate(sum.imported_at), <b>{sum.to_check.toLocaleString(numLocale())}</b>)}</p>
        : <p className="muted">{tr("Empty. Load a tariff below.")}</p>}

      {sum && sum.rows > 0 && sum.freshness && <>
        {sum.freshness.state !== "ok" && <div className="err" data-testid="stale">{trn("{0}. Calculations warn about it until a newer tariff is loaded or the limit is raised.", tb(sum.freshness.note))}</div>}
        <div className="row"><label>{tr("Warn when the tariff’s rates are older than")}{" "}<input type="number" min={30} max={3650} style={{ width: "5.5rem" }} value={age} onChange={(e) => setAge(e.target.value)} />{" "}{tr("days")}</label>
          <button disabled={!named || Number(age) === sum.freshness.max_age_days || !(Number(age) >= 30)} onClick={saveAge}>{tr("Save limit")}</button>
          {!named && <span className="muted">{tr("Enter your name at the top.")}</span>}</div>
      </>}

      {sum && sum.rows > 0 && <>
        <div className="row"><input style={{ flex: 1, minWidth: "16rem" }} placeholder={tr("Code (8517 13) or words from the description")} value={q} onChange={(e) => setQ(e.target.value)} />
          <label>{tr("Origin country")}{" "}<input style={{ width: "3.5rem" }} maxLength={2} placeholder={tr("CN")} value={origin} onChange={(e) => setOrigin(e.target.value.toUpperCase())} /></label></div>
        {rows && rows.length === 0 && <p className="muted">{tr("Nothing found.")}</p>}
        {rows && rows.length > 0 && <table><thead><tr><th>{tr("Code")}</th><th>{tr("Description")}</th><th>{tr("Unit")}</th><th>{tr("General duty")}</th><th></th></tr></thead><tbody>
          {rows.map((r) => <tr key={r.code}><td className="num">{r.code_text}</td>
            <td>{r.description}<div className="muted">{tb(r.heading)}</div></td><td>{r.unit || "-"}</td>
            <td>{r.mfn_rate != null ? pct(r.mfn_rate) : <span className="err">{r.mfn_text || tr("see tariff")}</span>}{r.has_exceptions && <div className="muted">{tr("has sub-cases")}</div>}</td>
            <td><button onClick={() => show(r.code, origin)}>{tr("Rates")}</button></td></tr>)}</tbody></table>}
        {open && <div className="letter">
          <div className="row"><b>{open.code_text}</b><span>{open.description}</span><button onClick={() => setOpen(null)}>{tr("Close")}</button></div>
          <div>{trn("General duty: {0}", <b>{open.applicable.mfn.rate != null ? pct(open.applicable.mfn.rate) : tb(open.applicable.mfn.text)}</b>)}{open.applicable.origin && <>{" "}{trn("· for origin {0}:", open.applicable.origin)}{" "}{open.applicable.preferential
              ? <b>{open.applicable.preferential.rate != null ? pct(open.applicable.preferential.rate) : tb(open.applicable.preferential.text)} ({open.applicable.preferential.agreement})</b>
              : tr("no agreement rate, the general duty applies")}</>}</div>
          {open.applicable.notes.map((n: string) => <div key={n} className="muted">{tb(n)}</div>)}
          <table><thead><tr><th>{tr("Agreement")}</th><th>{tr("Rate")}</th></tr></thead><tbody>
            {Object.entries(open.agreements).map(([k, v]) => <tr key={k}><td>{k}</td><td>{pct(v)}</td></tr>)}</tbody></table>
          <p className="muted">{tb(open.source)}{open.rate_date ? ` ${tr("· from {0}", day(open.rate_date))}` : ""}</p>
        </div>}
      </>}

      <h3>{tr("Load a tariff")}</h3>
      <p className="muted">{trn("From a table (CSV with the columns code, description, heading, unit, mfn_rate, mfn_text, has_exceptions, notes, agreements) made by the loader. The official PDF is read on the server by a command, which also saves that table: {0}. Loading replaces the whole registry.", <code>{tr("uv run python -m app.duty.loader --pdf tariff.pdf --source \"...\" --by \"your name\" --csv-out tariff.csv")}</code>)}</p>
      <div className="row">
        <input type="file" accept=".csv,text/csv" onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
        <input placeholder={tr("Which tariff (name, gazette)")} value={source} onChange={(e) => setSource(e.target.value)} />
        <label>{tr("rates from")}{" "}<input type="date" value={rateDate} onChange={(e) => setRateDate(e.target.value)} /></label>
        <button className="primary" disabled={!named || !file || !source.trim()} onClick={upload}>{tr("Load")}</button>
      </div>
      {!named && <div className="muted">{tr("Enter your name at the top: a person loads the tariff.")}</div>}
      {note && <div className={note.ok ? "ok-note" : "err"}>{tb(note.text)}</div>}
    </section>
  );
}
