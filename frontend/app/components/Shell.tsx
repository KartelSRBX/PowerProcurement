"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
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
    <button className="chip theme-switch" onClick={flip} aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`} title="Switch theme">
      {theme === "dark" ? "☾ Dark" : "☀ Light"}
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
      <span className={`chip ${down ? "bad" : "ok"}`}>{down ? "server unreachable" : "server online"}</span>
      {health && <Link className={`chip ${health.ai_provider === "mock" ? "warn" : "ok"}`} href="/settings">AI: {health.ai_provider === "mock" ? "off (mock)" : health.ai_provider}</Link>}
      {health && <Link className={`chip ${health.mail_mode === "real" ? "ok" : "warn"}`} href="/settings">mail: {health.mail_mode === "real" ? "real" : "demo"}</Link>}
      <ThemeSwitch />
      {health && health.mail_mode !== "real" && <a className="chip" href="http://localhost:8025" target="_blank" rel="noreferrer">Mailpit ↗</a>}
      {auth?.enabled && auth.user ? (
        <span className="person" data-testid="signed-in">Signed in: <b>{auth.user.name}</b> <span className="muted">({auth.user.roles.join(", ")})</span>{" "}
          <button onClick={async () => { await api("/auth/logout", { method: "POST" }); await refreshAuth(); }}>Sign out</button></span>
      ) : (
        <label className="person">Working as:
          <input placeholder="your name (needed for approvals)" value={person} onChange={(e) => setPerson(e.target.value)} />
        </label>
      )}
    </header>
  );
}

function Gate({ children }: { children: React.ReactNode }) {
  const { auth } = usePerson();
  if (auth?.enabled && !auth.user) return <Login />;
  return <>{children}</>;
}

export default function Shell({ children }: { children: React.ReactNode }) {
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
              <span className="nav-ico">{n.ico}</span>{n.label}
              {n.href === "/approvals" && waiting > 0 && <span className="chip warn" style={{ marginLeft: "auto" }}>{waiting}</span>}
              {n.href === "/today" && today > 0 && <span className="chip warn" style={{ marginLeft: "auto" }}>{today}</span>}
            </Link>
          ))}
          <div className="side-foot">{realMail === false && <>Demo: email goes only to Mailpit. </>}Every outgoing email is sent only after a person approves it.</div>
        </nav>
        <Top title={current?.label ?? "PowerProcurement"} />
        <main className={`hud-main ${narrow ? "narrow" : ""}`}><Gate>{children}</Gate></main>
      </div>
    </PersonProvider>
  );
}
