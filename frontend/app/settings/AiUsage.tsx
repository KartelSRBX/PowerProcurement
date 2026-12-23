"use client";

import { useState } from "react";
import { api, eur } from "../lib/api";
import { tr } from "../lib/i18n";

/** Documents the AI read this month against the number the subscription includes. */
export function AiUsage({ d, person, run, saved }: { d: any; person: string; run: (fn: () => Promise<void>) => Promise<void>; saved: (s: any, text: string) => void }) {
  const u = d.ai_usage;
  const [limit, setLimit] = useState(String(u.limit));
  const save = () => run(async () => {
    saved(await api<any>("/settings/ai/limit", { method: "PUT", json: { changed_by: person, monthly_documents: Number(limit) } }), "Document limit saved.");
  });
  return (
    <div data-testid="ai-usage" style={{ marginTop: ".8rem" }}>
      <div className="row"><b>{tr("Documents read by AI this month")}</b>
        <span className={`tag ${u.state === "over" ? "bad" : u.state === "near" ? "warn" : "ok"}`}>{tr("{0} of {1}", eur(u.documents), eur(u.limit))}</span>
        {u.over > 0 && <span className="tag bad">{tr("over the limit: {0}", eur(u.over))}</span>}</div>
      <p className="muted">{tr("One document is one email, supplier answer, customer answer or contract that the AI read. Letters and explanations it wrote are not documents ({0} this month). Above the limit the AI keeps working and the extra documents are settled separately. Tokens this month: {1} in, {2} out.", eur(u.other), eur(u.input_tokens), eur(u.output_tokens))}</p>
      <div className="row"><label>{tr("Included per month")}{" "}<input type="number" min={0} style={{ width: "7rem" }} value={limit} onChange={(e) => setLimit(e.target.value)} /></label>
        <button disabled={!person.trim()} onClick={save}>{tr("Save")}</button></div>
    </div>
  );
}
