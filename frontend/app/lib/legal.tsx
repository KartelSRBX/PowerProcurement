"use client";

import { tb, tr } from "./i18n";
export const SEV_LABEL: Record<string, string> = { red: "Risk", yellow: "Check", info: "Note" };
export const STATE_LABEL: Record<string, string> = { open: "Open", accepted: "Accepted", dismissed: "Dismissed", to_lawyer: "With the lawyer" };
export const ROLE_LABEL: Record<string, string> = { buy: "We buy", sell: "We sell", both: "Both sides" };
export const CITE_LABEL: Record<string, string> = {
  verified: "found in the loaded text",
  article_missing: "act loaded, article not found",
  not_loaded: "act not loaded yet",
};

export function toBase64(f: File) {
  return new Promise<string>((ok, no) => {
    const fr = new FileReader();
    fr.onload = () => ok(String(fr.result).split(",")[1] ?? "");
    fr.onerror = () => no(new Error(tr("the file could not be read in the browser")));
    fr.readAsDataURL(f);
  });
}

export function Sev({ s }: { s: string }) {
  return <span className={`sev ${s}`}>{tb(SEV_LABEL[s]) ?? s}</span>;
}

export function Cite({ c }: { c: any }) {
  return (
    <span className={`cite ${c.status}`} title={`${tb(c.title) || c.source}${c.heading ? " · " + tb(c.heading) : ""} — ${tb(CITE_LABEL[c.status]) ?? tb(c.status)}`}>
      {tb(c.short)}{c.article ? ` ${tr("art. {0}", c.article)}` : ""} · {tb(CITE_LABEL[c.status]) ?? tb(c.status)}
    </span>
  );
}
