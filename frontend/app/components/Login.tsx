"use client";

import { useState } from "react";
import { tr } from "../lib/i18n";
import { api } from "../lib/api";
import { usePerson } from "../lib/person";

/** Shown instead of the app when sign-in is on and nobody is signed in. */
export function Login() {
  const { refreshAuth, auth } = usePerson();
  const first = auth?.users_exist === false; // a new installation: the first person makes the administrator
  const [f, setF] = useState({ name: "", password: "" });
  const [err, setErr] = useState("");
  async function go() {
    setErr("");
    try { await api(first ? "/auth/bootstrap" : "/auth/login", { method: "POST", json: first ? { ...f, roles: ["admin"] } : f }); setF({ name: "", password: "" }); await refreshAuth(); window.dispatchEvent(new Event("pp-signed-in")); }
    catch (e: any) { setErr(e.message); }
  }
  return (
    <div className="letter" style={{ maxWidth: "26rem", margin: "4rem auto" }} data-testid="login">
      <h1>{first ? tr("Create the administrator") : tr("Sign in")}</h1>
      <p className="muted">{tr("PowerProcurement. Every action is recorded under the name you sign in with.")}</p>
      {first && <p className="muted">{tr("Nobody has an account here yet. Choose your name and a password of at least 10 characters; you add the others in Settings.")}</p>}
      <div className="row"><input placeholder={tr("name")} autoComplete="username" style={{ flex: 1 }} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></div>
      <div className="row"><input type="password" placeholder={tr("password")} autoComplete={first ? "new-password" : "current-password"} style={{ flex: 1 }} value={f.password} onChange={(e) => setF({ ...f, password: e.target.value })} onKeyDown={(e) => e.key === "Enter" && go()} /></div>
      {err && <div className="err">{err}</div>}
      <div className="row"><button className="primary" disabled={!f.name.trim() || !f.password} onClick={go}>{first ? tr("Create and sign in") : tr("Sign in")}</button></div>
    </div>
  );
}
