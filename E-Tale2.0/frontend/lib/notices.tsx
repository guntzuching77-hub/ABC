"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { get } from "./api";
import { useI18n } from "./i18n";

export type Notice = { id: string; kind: string; data: Record<string, string | number>; link: string | null; at: string; read: boolean };
const CHANGED = "etale-notices";
export const noticesChanged = () => window.dispatchEvent(new Event(CHANGED));

/** NTF-02: lonceng di kepala halaman dengan jumlah yang belum dibaca. */
export function Bell() {
  const { t } = useI18n();
  const [unread, setUnread] = useState(0);
  useEffect(() => {
    const load = () => { if (!document.hidden) get<{ unread: number }>("/notifications").then((n) => setUnread(n.unread)).catch(() => {}); };
    load();
    const timer = setInterval(load, 120_000);
    window.addEventListener(CHANGED, load);
    return () => { clearInterval(timer); window.removeEventListener(CHANGED, load); };
  }, []);
  return (
    <Link href="/notifications" className="bell" aria-label={`${t("notifications")}${unread ? `: ${unread} ${t("unread").toLowerCase()}` : ""}`}>
      <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 9a6 6 0 0 1 12 0c0 6 2 7 2 8H4c0-1 2-2 2-8M10 20a2 2 0 0 0 4 0" /></svg>
      {unread > 0 && <span aria-hidden="true">{unread > 99 ? "99+" : unread}</span>}
    </Link>
  );
}
