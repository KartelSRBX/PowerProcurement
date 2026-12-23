"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { type Lang, getLang, initLang, saveLang, tb, tr, trn } from "../lib/i18n";
import { api } from "../lib/api";
import { useRealMail } from "../lib/mail";
import { PersonProvider, usePerson } from "../lib/person";
import { Login } from "./Login";

const NAV = [
  { href: "/today", ico: "◔", label: "Today" },
  { href: "/checklists", ico: "⚑", label: "Checklists" },
  { href: "/", ico: "☰", label: "Requests" },
  { href: "/mail", ico: "✉", label: "Mail" },
  { href: "/approvals", ico: "✓", label: "Approvals" },
  { href: "/analytics", ico: "▥", label: "Message analytics" },
  { href: "/pricing", ico: "%", label: "Pricing analytics" },
  { href: "/tasks", ico: "☑", label: "Tasks" },
  { href: "/suppliers", ico: "⌂", label: "Suppliers" },
  { href: "/checks", ico: "✔", label: "Supplier checks" },
  { href: "/legal", ico: "§", label: "Legal" },
  { href: "/vault", ico: "🔒", label: "Access vault" },
  { href: "/articles", ico: "⌕", label: "Article matching" },
  { href: "/quote", ico: "€", label: "Offer" },
  { href: "/calculator", ico: "∑", label: "Calculator" },
  { href: "/savings", ico: "↘", label: "Savings" },
  { href: "/settings", ico: "⚙", label: "Settings" },
];

function LangSwitch() {
  const flip = () => { saveLang(getLang() === "sr" ? "en" : "sr"); window.dispatchEvent(new Event("pp-lang")); };
  return <button className="chip theme-switch" onClick={flip} data-testid="lang" title={getLang() === "sr" ? "Switch to English" : "Prebaci na srpski"}>{getLang() === "sr" ? "SR" : "EN"}</button>;
}

function ThemeSwitch() {
  const [theme, setTheme] = useState<"light" | "dark">("dark");
  useEffect(() => {
    const set = document.documentElement.dataset.theme;
    setTheme(set === "light" || set === "dark" ? set : window.matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark");
  }, []);
  const flip = () => {
    const next = theme === "dark" ? "light" : "dark";
    setTheme(next);
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem("pp_theme", next); } catch { /* storage blocked */ }
  };
  return (
    <button className="chip theme-switch" onClick={flip} aria-label={tr("Switch to {0} theme", theme === "dark" ? tr("light") : tr("dark"))} title={tr("Switch theme")}>
      {theme === "dark" ? tr("☾ Dark") : tr("☀ Light")}
    </button>
  );
}

function Top({ title }: { title: string }) {
  const { person, setPerson, auth, refreshAuth } = usePerson();
  const [health, setHealth] = useState<any>(null);
  const [down, setDown] = useState(false);
  useEffect(() => {
    const load = () => api("/health/ready").then((h) => { setHealth(h); setDown(false); }).catch(() => setDown(true));
    load();
    window.addEventListener("pp-settings", load);
    return () => window.removeEventListener("pp-settings", load);
  }, []);
  return (
    <header className="hud-top">
      <span className="title">{title}</span>
      <span className={`chip ${down ? "bad" : "ok"}`}>{down ? tr("server unreachable") : tr("server online")}</span>
      {health && <Link className={`chip ${health.ai_provider === "mock" ? "warn" : "ok"}`} href="/settings">AI: {health.ai_provider === "mock" ? tr("off (mock)") : health.ai_provider}</Link>}
      {health && <Link className={`chip ${health.mail_mode === "real" ? "ok" : "warn"}`} href="/settings">{trn("mail: {0}", health.mail_mode === "real" ? tr("real") : tr("demo"))}</Link>}
      <LangSwitch />
      <ThemeSwitch />
      {health && health.mail_mode !== "real" && <a className="chip" href="http://localhost:8025" target="_blank" rel="noreferrer">Mailpit ↗</a>}
      {auth?.enabled && auth.user ? (<span className="person" data-testid="signed-in">{trn("Signed in: {0}", <b>{auth.user.name}</b>)}{" "}<span className="muted">({auth.user.roles.map((x: string) => tb(x)).join(", ")})</span>{" "}
          <button onClick={async () => { await api("/auth/logout", { method: "POST" }); await refreshAuth(); }}>{tr("Sign out")}</button></span>) : (<label className="person">{tr("Working as:")}<input placeholder={tr("your name (needed for approvals)")} value={person} onChange={(e) => setPerson(e.target.value)} />
        </label>)}
    </header>
  );
}

function Gate({ children }: { children: React.ReactNode }) {
  const { auth } = usePerson();
  if (auth?.enabled && !auth.user) return <Login />;
  return <>{children}</>;
}

/** The language is known only in the browser, so nothing is drawn before it is read. Switching redraws the page. */
export default function Shell({ children }: { children: React.ReactNode }) {
  const [lang, setLang] = useState<Lang | null>(null);
  useEffect(() => {
    setLang(initLang());
    const change = () => setLang(getLang());
    window.addEventListener("pp-lang", change);
    return () => window.removeEventListener("pp-lang", change);
  }, []);
  return lang && <Frame key={lang}>{children}</Frame>;
}

function Frame({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [waiting, setWaiting] = useState(0);
  const [today, setToday] = useState(0);
  const realMail = useRealMail();
  useEffect(() => {
    const load = () => {
      api<any[]>("/approvals").then((a) => setWaiting(a.length)).catch(() => setWaiting(0));
      api<any>("/summary/today").then((a) => setToday(a.total)).catch(() => setToday(0));
    };
    load();
    window.addEventListener("pp-signed-in", load);
    return () => window.removeEventListener("pp-signed-in", load);
  }, [path]);
  const active = (href: string) => (href === "/" ? path === "/" || path.startsWith("/requests") : path.startsWith(href));
  const current = NAV.find((n) => active(n.href));
  const narrow = path === "/" || path.startsWith("/requests") || path === "/today";
  return (
    <PersonProvider>
      <div className="hud">
        <nav className="hud-side">
          <div className="brand">POWER<b>PROCUREMENT</b></div>
          {NAV.map((n) => (
            <Link key={n.href} href={n.href} className={`nav-item ${active(n.href) ? "active" : ""}`}>
              <span className="nav-ico">{n.ico}</span>{tb(n.label)}
              {n.href === "/approvals" && waiting > 0 && <span className="chip warn" style={{ marginLeft: "auto" }}>{waiting}</span>}
              {n.href === "/today" && today > 0 && <span className="chip warn" style={{ marginLeft: "auto" }}>{today}</span>}
            </Link>
          ))}
          <div className="side-foot">{realMail === false && <>{tr("Demo: email goes only to Mailpit.")}{" "}</>}{tr("Every outgoing email is sent only after a person approves it.")}</div>
        </nav>
        <Top title={tb(current?.label) ?? "PowerProcurement"} />
        <main className={`hud-main ${narrow ? "narrow" : ""}`}><Gate>{children}</Gate></main>
      </div>
    </PersonProvider>
  );
}
