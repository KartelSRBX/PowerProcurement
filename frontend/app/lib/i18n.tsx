"use client";

import { Fragment, createElement, type ReactNode } from "react";
import { SR_UI } from "./sr";
import { SR_SERVER } from "./sr-server";

const SR: Record<string, string> = { ...SR_UI, ...SR_SERVER };

export type Lang = "en" | "sr";
const KEY = "pp_lang";
let current: Lang = "en";

/** The saved choice, else Serbian for a browser set to Serbian (or a language its readers share), else English. */
export function initLang(): Lang {
  let saved: string | null = null;
  try { saved = localStorage.getItem(KEY); } catch { /* storage blocked */ }
  current = saved === "sr" || saved === "en" ? saved : /^(sr|hr|bs|sh|cnr)\b/i.test(navigator.language) ? "sr" : "en";
  document.documentElement.lang = current === "sr" ? "sr-Latn" : "en";
  return current;
}

export function saveLang(lang: Lang) {
  try { localStorage.setItem(KEY, lang); } catch { /* storage blocked */ }
  current = lang;
  document.documentElement.lang = lang === "sr" ? "sr-Latn" : "en";
}

export const getLang = () => current;
/** Locales for numbers and dates. */
export const numLocale = () => (current === "sr" ? "sr-Latn-RS" : "en");
export const dateLocale = () => (current === "sr" ? "sr-Latn-RS" : "en-GB");

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;
/** A date without a time, "2027-01-08", the way the reader writes it; anything else comes back as it is. */
export const day = (iso?: string | null) =>
  iso && ISO_DAY.test(iso) ? new Date(iso + "T00:00:00").toLocaleDateString(dateLocale(), { day: "numeric", month: "numeric", year: "numeric" }).replace(/\.$/, "") : iso ?? "";

const found = (text: string) => (current === "sr" ? SR[text] ?? text : text);

/** Interface text. The English text is the key; {0}, {1} are filled with the arguments. */
export function tr(text: string, ...args: unknown[]): string {
  return found(text).replace(/\{(\d+)\}/g, (whole, n) => (Number(n) < args.length ? String(args[Number(n)] ?? "") : whole));
}

/** The same, when some of the arguments are elements. */
export function trn(text: string, ...args: ReactNode[]): ReactNode {
  const parts = found(text).split(/\{(\d+)\}/).map((p, i) => (i % 2 ? args[Number(p)] : p));
  return createElement(Fragment, null, ...parts);
}

type Pattern = { re: RegExp; to: string; size: number };
let patterns: Pattern[] | null = null;
const esc = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

/** Text that came from the server (a status, a reason, an error): an exact entry, or an entry with {0} in it
 *  that fits. Anything not in the dictionary, such as a name or a person's note, is shown as it is. */
export function tb(text: string): string;
export function tb(text: string | null | undefined): string | null | undefined;
export function tb(text: any): any {
  if (current !== "sr" || typeof text !== "string" || !text) return text;
  if (SR[text] !== undefined) return SR[text];
  // A heading in front of a finding ("No warranty clause: no warranty clause found") is two texts.
  const colon = text.indexOf(": ");
  if (colon > 0 && SR[text.slice(0, colon)] !== undefined) return `${SR[text.slice(0, colon)]}: ${tb(text.slice(colon + 2))}`;
  patterns ??= Object.entries(SR_SERVER).filter(([k]) => /\{\d+\}/.test(k)).map(([k, to]) => {
    const size = k.replace(/\{\d+\}/g, "").length;
    // A short ending ("{0} days") takes one word, so that it does not rewrite a person's sentence.
    const value = size <= 12 && /^\{0\}[^{]*$/.test(k) ? "(\\S+)" : "([\\s\\S]+?)";
    return { re: new RegExp(`^${k.split(/\{\d+\}/).map(esc).join(value)}$`), to, size };
  }).filter((p) => p.size > 3).sort((a, b) => b.size - a.size);
  for (const p of patterns) {
    const m = p.re.exec(text);
    if (m) return p.to.replace(/\{(\d+)\}/g, (_w, n) => tbList(m[Number(n) + 1] ?? ""));
  }
  return text;
}

/** A value inside a server text: one text, or a list of known ones. An entry may have a comma of its own
 *  ("import clearance, duty and taxes"), so the longest one that fits is taken first. */
function tbList(value: string): string {
  if (ISO_DAY.test(value)) return day(value);
  const parts = value.split(", ");
  const out: string[] = [];
  for (let i = 0; i < parts.length;) {
    let end = parts.length;
    while (end > i && SR[parts.slice(i, end).join(", ")] === undefined) end--;
    if (end === i) return tb(value);
    out.push(SR[parts.slice(i, end).join(", ")]);
    i = end;
  }
  return out.join(", ");
}
