"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Fragment, useEffect, useState } from "react";
import { get } from "./api";
import { Key, useI18n } from "./i18n";
import type { Me } from "./session";

const PATHS = {
  home: "M3 11 12 4l9 7M5 10v10h5v-6h4v6h5V10",
  foundations: "M3 10 12 4l9 6M5 10v8m5-8v8m4-8v8m5-8v8M3 21h18",
  schools: "M2 9l10-5 10 5-10 5zM6 12v5c3 3 9 3 12 0v-5M22 9v6",
  levels: "M4 20h4v-5H4zM10 20h4V10h-4zM16 20h4V4h-4z",
  transfers: "M4 8h14l-4-4M20 16H6l4 4",
  users: "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M16 3.500a4 4 0 0 1 0 7.500M18 15c3 .500 4 3 4 6",
  classes: "M4 5a2 2 0 0 1 2-2h14v15H6a2 2 0 0 0-2 2zm0 15a2 2 0 0 0 2 2h14v-4M8 8h8M8 12h5",
  logs: "M12 7v5l3 2M3.500 9a9 9 0 1 1-.500 3M3 4v5h5",
  password: "M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4",
};

export const Icon = ({ name }: { name: keyof typeof PATHS }) => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
);

export type Item = { key: "foundations" | "schools" | "levels" | "transfers" | "users" | "classes" | "logs"; href: string };

const GROUP: Partial<Record<Item["key"] | "home", Key>> = {
  foundations: "g_org", schools: "g_org", levels: "g_org", transfers: "g_org", users: "g_people", classes: "g_people", logs: "g_system",
};

/** Menu yang boleh dilihat pengguna ini, mengikuti hak aksesnya. */
export function menuFor(me: Me): Item[] {
  if (!me.roles.some((r) => !["student", "parent"].includes(r.role))) return [];
  const read = (feature: string) => me.permissions[feature]?.includes("R");
  const onlyTeacher = me.roles.every((r) => r.role === "teacher");
  const all: [Item["key"], boolean | undefined][] = [
    ["foundations", read("foundations")], ["schools", read("schools")], ["levels", read("platform")],
    ["transfers", read("transfers")], ["users", read("users") && !onlyTeacher],
    ["classes", read("assignment")], ["logs", read("activity_log")],
  ];
  return all.filter(([, ok]) => ok).map(([key]) => ({ key, href: `/${key}` }));
}

export function Cards({ me }: { me: Me }) {
  const { t } = useI18n();
  const items = menuFor(me);
  if (!items.length) return null;
  return (
    <div className="tiles">
      {items.map((i) => (
        <Link className={`tile ${i.key}`} href={i.href} key={i.key}>
          <span className="ico"><Icon name={i.key} /></span>
          <strong>{t(i.key as Key)}</strong>
          <small>{t(`d_${i.key}` as Key)}</small>
        </Link>
      ))}
    </div>
  );
}

/** Menu tetap: di samping pada layar lebar, di bawah pada HP. */
export function Nav() {
  const { t } = useI18n();
  const path = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => { get<Me>("/auth/me").then(setMe).catch(() => {}); }, []);
  const items = me && !me.must_change_password ? menuFor(me) : [];
  return (
    <nav className="nav" aria-label="Menu">
      {[{ key: "home" as const, href: "/" }, ...items].map((i, n, all) => (
        <Fragment key={i.key}>
          {GROUP[i.key] && GROUP[i.key] !== GROUP[all[n - 1]?.key] && <p className="group">{t(GROUP[i.key]!)}</p>}
          <Link href={i.href} aria-current={path === i.href ? "page" : undefined}>
            <Icon name={i.key} /><span>{t(i.key as Key)}</span>
          </Link>
        </Fragment>
      ))}
      <Link className="last" href="/password"><Icon name="password" /><span>{t("changeMine")}</span></Link>
    </nav>
  );
}
