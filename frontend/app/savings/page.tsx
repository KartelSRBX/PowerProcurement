"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { tb, tr, trn } from "../lib/i18n";
import { api, dec, eur } from "../lib/api";

const sign = (n: number | null) => (n == null ? "-" : `${n > 0 ? "+" : ""}${eur(n)}`);

export default function Savings() {
  const [d, setD] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api<any>("/savings").then(setD).catch((e) => setErr(e.message)); }, []);
  if (!d) return <p>{err || tr("Loading...")}</p>;
  const t = d.totals;
  return (
    <>
      <h1>{tr("Savings ledger")}</h1>
      <p className="muted">{trn("For each order a person records a baseline: what the goods would have cost without the buyer’s work, and on what basis. {0} is the baseline minus what was agreed (the offer behind the order). {1} is the baseline minus the supplier’s invoice, counted only once a person has accepted that invoice. Goods without VAT, in EUR at the Settings rates; freight and duty are not in this ledger.", <b>{tr("Negotiated")}</b>, <b>{tr("Realized")}</b>)}</p>
      <div className="kpis" data-testid="savings-totals">
        <div className="kpi"><div className="v">{sign(t.negotiated_saving_eur)}</div><div className="l">{trn("negotiated saving, EUR · {0}% of {1} baseline · {2} order(s)", t.negotiated_saving_pct ?? "-", eur(t.baseline_eur), t.orders)}</div></div>
        <div className="kpi"><div className="v">{sign(t.realized_saving_eur)}</div><div className="l">{trn("realized saving, EUR · {0}% of {1} · {2} order(s) with an accepted invoice{3}", t.realized_saving_pct ?? "-", eur(t.realized_baseline_eur), t.realized_orders, t.realized_accepted_with_difference > 0 && tr(", {0} accepted with a difference", t.realized_accepted_with_difference))}</div></div></div>
      <div className="row"><a href="/api/savings/export.xlsx"><button>{tr("Export to Excel")}</button></a></div>
      {d.orders_without_baseline > 0 && <p className="muted">{trn("{0} order(s) have no baseline yet and are not counted. Set one on the order’s page.", d.orders_without_baseline)}</p>}
      {d.rows.length === 0 ? <p className="muted">{tr("No baselines yet.")}</p> :
        <table><thead><tr><th>{tr("Order")}</th><th>{tr("Supplier")}</th><th>{tr("Baseline")}</th><th>{tr("Agreed")}</th><th>{tr("Negotiated")}</th><th>{tr("Invoice")}</th><th>{tr("Realized")}</th></tr></thead><tbody>
          {d.rows.map((r: any) => <tr key={r.order_id}>
            <td><Link href={`/requests/${r.request_id}`}>{trn("PO #{0}", r.order_id)}</Link></td><td>{r.supplier}</td>
            <td className="num">{eur(r.baseline_eur)}<div className="muted">{tb(r.basis_label)}{r.note && `: ${tb(r.note)}`}</div></td>
            <td className="num">{eur(r.negotiated_eur)}</td>
            <td className={`num ${r.negotiated_saving_eur < 0 ? "bad" : ""}`}>{sign(r.negotiated_saving_eur)}<div className="muted">{dec(r.negotiated_saving_pct, 1)}%</div></td>
            <td>{r.invoice_number ? <>{r.invoice_number}<div className="muted">{eur(r.invoiced_eur)} · {r.invoice_state}{r.invoice_differs && ` ${tr("(differs from the order)")}`}</div></> : <span className="muted">{tr("none")}</span>}</td>
            <td className={`num ${r.realized_saving_eur != null && r.realized_saving_eur < 0 ? "bad" : ""}`}>{r.realized_saving_eur == null ? <span className="muted">{tr("not yet")}</span> : <>{sign(r.realized_saving_eur)}<div className="muted">{dec(r.realized_saving_pct, 1)}%</div></>}</td></tr>)}</tbody></table>}
    </>
  );
}
