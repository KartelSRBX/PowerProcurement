"use client";

import { useEffect, useState } from "react";
import { tb, tr, trn } from "../lib/i18n";
import { api } from "../lib/api";

/** What a letter says now compared with the plain template for the same facts. A hint for the reader; it blocks nothing. */
export function ChangesVsTemplate({ changes, draftedBy }: { changes: any; draftedBy?: string }) {
  if (!changes) return null;
  if (!changes.known) return <div className="muted" data-testid="changes">{tr("No template to compare with: this letter was drafted before templates were kept.")}</div>;
  const who = draftedBy?.startsWith("AI") ? "The AI wrote this text" : "The template wrote this text";
  if (!changes.changed) return <div className="muted" data-testid="changes">{trn("Same as the template. {0}, and nobody has changed it.", tb(who))}</div>;
  const shown = changes.lines.filter((l: any) => l.op !== "same");
  return (
    <details open data-testid="changes" className="letter">
      <summary>{trn("{0} {1} line(s) added, {2} removed{3}", <b>{tr("Changed from the template:")}</b>, changes.added, changes.removed, draftedBy ? ` ${tr("· drafted by {0}", draftedBy)}` : "")}</summary>
      <pre className="body-text" style={{ margin: ".4rem 0 0" }}>
        {shown.map((l: any, i: number) => <div key={i} style={{ color: l.op === "add" ? "var(--ok, #1a7f37)" : "var(--bad, #b42318)" }}>{l.op === "add" ? "+ " : "− "}{tb(l.text) || " "}</div>)}
      </pre>
    </details>
  );
}

/** How long decisions on letters take, and how often the text differs from the template. */
export function ReviewStats({ days }: { days: number }) {
  const [s, setS] = useState<any>(null);
  useEffect(() => { api(`/approvals/stats?days=${days}`).then(setS).catch(() => setS(null)); }, [days]);
  if (!s) return null;
  const fmt = (m: number | null) => (m == null ? "—" : m < 90 ? `${m} min` : `${(m / 60).toFixed(1)} h`);
  const share = (x: { compared: number; changed: number }) => (x.compared ? tr("{0} of {1} changed", x.changed, x.compared) : tr("nothing compared yet"));
  return (
    <section data-testid="review-stats">
      <h2>{tr("Letter review")}</h2>
      {s.decided === 0 ? <p className="muted">{trn("No letter was decided in the last {0} days.", s.days)}</p> : (<table><thead><tr><th>{tr("Letter")}</th><th className="num">{tr("Decided")}</th><th className="num">{tr("Approved")}</th><th className="num">{tr("Rejected")}</th><th className="num">{tr("Median time")}</th><th className="num">{tr("Longest")}</th><th>{tr("Differs from template")}</th></tr></thead>
          <tbody>{s.kinds.map((k: any) => <tr key={k.kind}><td>{tb(k.kind)}</td><td className="num">{k.decided}</td><td className="num">{k.approved}</td><td className="num">{k.rejected}</td><td className="num">{fmt(k.median_minutes)}</td><td className="num">{fmt(k.longest_minutes)}</td><td>{k.compared ? tr("{0} of {1}", k.changed, k.compared) : "—"}</td></tr>)}</tbody></table>)}
      <p className="muted">{trn("AI drafts: {0} · template drafts: {1}. {2}", share(s.by_source.AI), share(s.by_source.template), tb(s.note))}{s.decided_without_time > 0 ? ` ${tr("{0} older decision(s) have no recorded time.", s.decided_without_time)}` : ""}</p>
    </section>
  );
}
