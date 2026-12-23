"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { tb, tr, trn, day } from "../../lib/i18n";
import { api } from "../../lib/api";

/** What a person recorded about the articles on this request: end of life, and the replacements and equivalents linked to them. */
export function ItemNotes({ id, refresh }: { id: string | number; refresh: unknown }) {
  const [notes, setNotes] = useState<any[]>([]);
  useEffect(() => { api<any>(`/requests/${id}/signals`).then((s) => setNotes(s.item_notes ?? [])).catch(() => setNotes([])); }, [id, refresh]);
  if (notes.length === 0) return null;
  return (
    <div data-testid="item-notes">
      {notes.map((n) => <div className="letter" key={n.item_id}>
        <div className="row"><b>{n.description}</b>
          {n.record?.brand && <span className="tag">{n.record.brand}</span>}
          {n.record?.eol && <span className="tag bad">{trn("end of life{0}", n.record.eol_since ? ` ${tr("since {0}", day(n.record.eol_since))}` : "")}</span>}
          {n.record?.eol_note && <span className="muted">{n.record.eol_note}</span>}</div>
        {n.links.map((l: any) => <div key={l.id} className="muted">{l.relation === "equivalent" ? tr("equivalent to") : l.relation} <b>{tb(l.label)}</b>{l.other_eol && <span className="tag bad" style={{ marginLeft: 4 }}>{tr("also end of life")}</span>}{trn("{0} · entered by {1}", l.note && ` · ${tb(l.note)}`, l.set_by)}</div>)}
      </div>)}
      <div className="muted">{tr("Entered by a person on the")}{" "}<Link href="/articles">{tr("Article matching")}</Link>{" "}{tr("tab (Notes). The app only repeats it.")}</div>
    </div>
  );
}
