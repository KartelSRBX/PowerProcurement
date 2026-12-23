"use client";

import { Fragment, createElement, type ReactNode } from "react";
import { SR } from "./sr";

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
  patterns ??= Object.entries(SR).filter(([k]) => /\{\d+\}/.test(k)).map(([k, to]) => ({
    re: new RegExp(`^${k.split(/\{\d+\}/).map(esc).join("([\\s\\S]+?)")}$`), to, size: k.replace(/\{\d+\}/g, "").length,
  })).filter((p) => p.size > 5).sort((a, b) => b.size - a.size);
  for (const p of patterns) {
    const m = p.re.exec(text);
    if (m) return p.to.replace(/\{(\d+)\}/g, (_w, n) => tb(m[Number(n) + 1]) ?? "");
  }
  return text;
}
