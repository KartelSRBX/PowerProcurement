"use client";

import { useEffect, useState } from "react";
import { tr } from "./i18n";
import { api } from "./api";

/** True when approved letters go to real recipients, false in the demo (Mailpit), null until known. */
export function useRealMail(): boolean | null {
  const [real, setReal] = useState<boolean | null>(null);
  useEffect(() => { api<any>("/health/ready").then((h) => setReal(h.mail_mode === "real")).catch(() => setReal(null)); }, []);
  return real;
}

/** Where the approved letter goes, as a tail for the approve buttons. */
export function MailTo() {
  return useRealMail() === false ? <>{" "}{tr("(demo: to Mailpit)")}</> : null;
}
