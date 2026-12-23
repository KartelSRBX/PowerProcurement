"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { dateLocale, tb, tr, trn } from "../lib/i18n";
import { api } from "../lib/api";

/** One screen: what needs a person today, read from records the app already keeps. Nothing is sent from here. */
export default function Today() {
  const [v, setV] = useState<any>(null);
  const [err, setErr] = useState("");
  useEffect(() => { api<any>("/summary/today").then(setV).catch((e) => setErr(e.message)); }, []);
  if (!v) return <p>{err || tr("Loading...")}</p>;
  const busy = v.sections.filter((s: any) => s.count > 0), quiet = v.sections.filter((s: any) => s.count === 0);
  return (
    <>
      <h1>{tr("Today")}{" "}<span className={`tag ${v.total ? "warn" : "ok"}`}>{v.total ? tr("{0} to look at", v.total) : tr("nothing waiting")}</span></h1>
      <p className="muted">{trn("{0}. This page only collects what other pages already track; each line opens the place where it is handled. Limits (days of silence, days before an offer or a contract runs out) are in Settings.", new Date(v.date + "T00:00:00").toLocaleDateString(dateLocale(), { weekday: "long", day: "numeric", month: "long", year: "numeric" }).replace(/\.$/, ""))}</p>
      {busy.map((s: any) => (
        <section key={s.key} data-testid={`sum-${s.key}`}>
          <h2><Link href={s.href}>{tb(s.title)}</Link> <span className="tag warn">{s.count}</span></h2>
          {s.note && <div className="muted">{tb(s.note)}</div>}
          {s.items.map((i: any, n: number) => (
            <div key={n} className="row" style={{ margin: ".25rem 0" }}><span className={`tag ${i.tone}`}>●</span><Link href={i.href}>{tb(i.text)}</Link></div>))}
          {s.more > 0 && <div className="muted">{trn("and {0} more:", s.more)}{" "}<Link href={s.href}>{tr("open the full list")}</Link></div>}
        </section>))}
      {quiet.length > 0 && <section><h2>{tr("Nothing waiting")}</h2>
        <div className="muted">{quiet.map((s: any) => s.title).map((x: string) => tb(x)).join(" · ")}</div></section>}
    </>
  );
}
