import { dateLocale, numLocale, tb } from "./i18n";

export async function api<T = any>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init ?? {};
  const res = await fetch(`/api${path}`, {
    ...rest,
    headers: { "content-type": "application/json", ...(rest.headers ?? {}) },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
    cache: "no-store",
  });
  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (res.status === 401 && typeof window !== "undefined" && !path.startsWith("/auth/")) window.dispatchEvent(new Event("pp-auth"));
  if (!res.ok) throw new Error(typeof data?.detail === "string" ? tb(data.detail) : JSON.stringify(data?.detail ?? data));
  return data as T;
}

/** Money: whole amounts without decimals, all others with two. */
export const eur = (n: number) => n.toLocaleString(numLocale(), { minimumFractionDigits: Number.isInteger(Math.round(n * 100) / 100) ? 0 : 2, maximumFractionDigits: 2 });
/** A unit price: two decimals as in money, up to four when the supplier gave them. */
export const price = (n: number | string) => Number(n).toLocaleString(numLocale(), { minimumFractionDigits: Number.isInteger(Number(n)) ? 0 : 2, maximumFractionDigits: 4 });
/** A number as it is, up to four decimals, such as a score. */
export const num = (n: number | string) => Number(n).toLocaleString(numLocale(), { maximumFractionDigits: 4 });
export const dec = (n: number, digits = 1) => n.toLocaleString(numLocale(), { minimumFractionDigits: digits, maximumFractionDigits: digits });

export const fmtDate = (iso?: string | null) =>
  iso ? new Date(iso).toLocaleString(dateLocale(), { day: "2-digit", month: "2-digit", year: "2-digit", hour: "2-digit", minute: "2-digit" }) : "";
