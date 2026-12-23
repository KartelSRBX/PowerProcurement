"use client";

import { useEffect, useState } from "react";
import { tb, tr, trn } from "../lib/i18n";
import { api, dec, eur } from "../lib/api";

const CLASSES = ["A", "B", "C"];
const STEADY = ["X", "Y", "Z"];

/** ABC by spend and XYZ by the steadiness of monthly demand, from the purchase orders. Boundaries are set in Settings. */
export function AbcXyz() {
  const [d, setD] = useState<any>(null);
  const [pick, setPick] = useState<string | null>(null);
  useEffect(() => { api("/analytics/abc-xyz").then(setD).catch(() => setD(null)); }, []);
  if (!d) return null;
  const b = d.boundaries;
  const cell = (a: string, x: string) => d.matrix[a + x];
  const rows = d.rows.filter((r: any) => !pick || r.class === pick || (pick.endsWith("-") && r.abc === pick[0] && !r.xyz));
  return (
    <section data-testid="abcxyz">
      <h2>{tr("ABC / XYZ of the articles bought")}{" "}<a style={{ float: "right", fontWeight: 400 }} href="/api/analytics/abc-xyz.xlsx">{tr("Download Excel")}</a></h2>
      {d.rows.length === 0 ? <p className="muted">{trn("No purchase order with prices per article in the last {0} months, so there is nothing to classify yet.", d.window_months)}</p> : <>
        <p className="muted">{trn("A: articles that make up the first {0}% of spend, B: up to {1}%, C: the rest. X: monthly quantity varies by up to {2} (standard deviation over mean), Y: up to {3}, Z: more. {4} order(s), {5} EUR, last {6} months.", b.a_pct, b.b_pct, b.x_max, b.y_max, d.orders_used, eur(d.total_spend_eur), d.window_months)}</p>
        {!d.xyz_available && <div className="err" data-testid="xyz-note">{tb(d.xyz_note)}</div>}
        <table><thead><tr><th></th>{(d.xyz_available ? STEADY : ["-"]).map((x) => <th key={x} className="num">{x === "-" ? tr("no XYZ yet") : x}</th>)}</tr></thead>
          <tbody>{CLASSES.map((a) => <tr key={a}><td><b>{a}</b></td>{(d.xyz_available ? STEADY : ["-"]).map((x) => {
            const c = cell(a, x); const code = a + x;
            return <td key={x} className="num"><a href="#" onClick={(e) => { e.preventDefault(); setPick(pick === code ? null : code); }}>{trn("{0} · {1} EUR", c.articles, eur(c.spend_eur))}</a></td>;
          })}</tr>)}</tbody></table>
        <table style={{ marginTop: ".8rem" }}><thead><tr><th>{tr("Article")}</th><th className="num">{tr("Orders")}</th><th className="num">{tr("Quantity")}</th><th className="num">{tr("Spend EUR")}</th><th className="num">{tr("Share")}</th><th className="num">{tr("Cumulative")}</th><th>{tr("ABC")}</th><th className="num">{tr("Variation")}</th><th>{tr("XYZ")}</th></tr></thead>
          <tbody>{rows.map((r: any) => <tr key={r.key}><td>{tb(r.label)}</td><td className="num">{r.orders}</td><td className="num">{r.quantity}</td><td className="num">{eur(r.spend_eur)}</td><td className="num">{dec(r.share_pct, 1)}%</td><td className="num">{dec(r.cumulative_pct, 1)}%</td><td><span className="tag">{r.abc}</span></td><td className="num">{r.cv ?? "—"}</td><td>{r.xyz ? <span className="tag">{r.xyz}</span> : "—"}</td></tr>)}</tbody></table>
        {pick && <p className="muted">{trn("Showing class {0} only.", tb(pick.replace("-", "")))}{" "}<a href="#" onClick={(e) => { e.preventDefault(); setPick(null); }}>{tr("Show all")}</a></p>}
        <p className="muted">{tb(d.note)} {d.orders_not_itemised > 0 ? `${tr("{0} order(s) have no price per article and are left out.", d.orders_not_itemised)} ` : ""}{d.orders_cancelled > 0 ? tr("{0} cancelled order(s) are not counted.", d.orders_cancelled) : ""}</p>
      </>}
    </section>
  );
}
