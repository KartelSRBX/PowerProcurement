"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { tr, trn } from "../lib/i18n";
import { api, eur, price } from "../lib/api";
import { usePerson } from "../lib/person";
import { Notes } from "./Notes";

function Lines({ g, qty }: { g: any; qty?: number | null }) {
  const best = g.lines.find((l: any) => !l.sanctioned && !l.expired);
  return (
    <table>
      <thead><tr><th>{tr("Supplier")}</th><th>{tr("Price")}</th><th>{tr("≈ EUR / pc")}</th><th>MOQ</th><th>{tr("Lead time, days")}</th>{qty != null && <th>{tr("Total, EUR")}</th>}<th></th></tr></thead>
      <tbody>{g.lines.map((l: any) => (
        <tr key={l.supplier_id} style={l.sanctioned || l.expired ? { opacity: 0.55 } : undefined}>
          <td>{l.supplier} ({l.country})</td><td className="num">{price(l.unit_price)} {l.currency}</td>
          <td className={`num ${best && l.supplier_id === best.supplier_id ? "best" : ""}`}>{eur(l.price_eur)}</td>
          <td className="num">{l.moq}</td><td className="num">{l.lead_time_days}</td>
          {qty != null && <td className="num">{eur(l.line_total_eur)}</td>}
          <td>{l.sanctioned && <span className="tag bad">{tr("sanctioned")}</span>} {l.expired && <span className="tag bad">{tr("price list expired")}</span>} {qty != null && !l.moq_ok && <span className="tag warn">{tr("order below MOQ")}</span>} {best && l.supplier_id === best.supplier_id && <span className="tag ok">{tr("best price")}</span>}</td>
        </tr>))}</tbody>
    </table>
  );
}

function Group({ g, qty }: { g: any; qty?: number | null }) {
  return (
    <section>
      <h2>{g.description} <span className="tag">{g.keyword}</span></h2>
      <div className="row"><span className="tag acc">{trn("suppliers: {0}", g.suppliers)}</span>
        {g.min_eur != null && <span className="tag">{trn("min {0}", eur(g.min_eur))}</span>}{g.median_eur != null && <span className="tag">{trn("median {0}", eur(g.median_eur))}</span>}{g.max_eur != null && <span className="tag">{trn("max {0}", eur(g.max_eur))}</span>}
        <span className="muted">{tr("EUR per piece at the demo rate; price lists are synthetic and unconfirmed")}</span></div>
      <Lines g={g} qty={qty} />
    </section>
  );
}

function Inner() {
  const params = useSearchParams();
  const { person } = usePerson();
  const [mode, setMode] = useState<"catalog" | "request" | "notes">(params.get("request") ? "request" : "catalog");
  const [q, setQ] = useState("");
  const [hits, setHits] = useState<any[]>([]);
  const [reqs, setReqs] = useState<any[]>([]);
  const [rid, setRid] = useState(params.get("request") ?? "");
  const [matches, setMatches] = useState<any[]>([]);
  const [err, setErr] = useState("");

  useEffect(() => { const t = setTimeout(() => api(`/articles/search?q=${encodeURIComponent(q)}`).then(setHits).catch((e) => setErr(e.message)), 200); return () => clearTimeout(t); }, [q]);
  useEffect(() => { api<any[]>("/requests").then(setReqs).catch((e) => setErr(e.message)); }, []);
  useEffect(() => { if (rid) api(`/requests/${rid}/articles`).then((m) => { setMatches(m); setErr(""); }).catch((e) => setErr(e.message)); else setMatches([]); }, [rid]);

  return (
    <>
      <div className="tabs">
        <div className={`tab ${mode === "catalog" ? "active" : ""}`} onClick={() => setMode("catalog")}>{tr("Catalog search")}</div>
        <div className={`tab ${mode === "request" ? "active" : ""}`} onClick={() => setMode("request")}>{tr("Request items")}</div>
        <div className={`tab ${mode === "notes" ? "active" : ""}`} onClick={() => setMode("notes")}>{tr("Notes: end of life, replacements")}</div>
      </div>
      {err && <div className="err">{err}</div>}
      {mode === "catalog" && (<>
          <div className="row"><input autoFocus style={{ width: "24rem", maxWidth: "100%" }} placeholder={tr("Part, name or supplier: stm32, 0603, ...")} value={q} onChange={(e) => setQ(e.target.value)} /><span className="muted">{trn("articles found: {0}", hits.length)}</span></div>
          {hits.map((g) => <Group key={g.keyword} g={g} />)}
          {hits.length === 0 && <p className="muted">{tr("Nothing found. Add a price line on the “Suppliers” tab.")}</p>}
        </>)}
      {mode === "notes" && <Notes person={person} />}
      {mode === "request" && (<>
          <div className="row"><select value={rid} onChange={(e) => setRid(e.target.value)}><option value="">{tr("select a request")}</option>
            {reqs.map((r) => <option key={r.id} value={r.id}>#{r.id} · {r.sender} · {r.subject}</option>)}</select>
            {rid && <Link href={`/requests/${rid}`}>{tr("request pipeline")}</Link>}</div>
          <p className="muted">{tr("Matching is rule-based: a price-list key must appear in the item description or part number. This is not AI, so an empty result means “no such key in the price lists”, not “no such product exists”.")}</p>
          {matches.map((it) => (
            <div key={it.item_id}>
              <h2 style={{ margin: "1rem 0 .2rem" }}>{it.quantity ?? "?"} × {it.description} {it.part_number && <span className="tag">{it.part_number}</span>}</h2>
              {it.matches.length === 0 && <section><span className="tag bad">{tr("article not found")}</span> <span className="muted">{tr("Add it to a supplier price list (the “Suppliers” tab) or request an offer by hand.")}</span></section>}
              {it.matches.map((g: any) => <Group key={g.keyword} g={g} qty={it.quantity} />)}
            </div>))}
        </>)}
    </>
  );
}

export default function Articles() {
  return <Suspense fallback={<p>{tr("Loading...")}</p>}><Inner /></Suspense>;
}
