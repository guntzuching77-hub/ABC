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
  plans: "M3 12V4h8l10 10-8 8zM7.500 8.500h.010",
  subscriptions: "M4 5h16v14H4zM4 10h16M8 15h4",
  invoices: "M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6",
  fees: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v10M15 9.500c-.600-1-1.700-1.300-3-1.300-1.500 0-2.800.600-2.800 1.900 0 2.700 5.800 1.100 5.800 3.900 0 1.300-1.400 1.900-3 1.900-1.400 0-2.600-.400-3.200-1.500",
  creators: "M4 20h4L19 9a2.800 2.800 0 0 0-4-4L4 16zM13.500 6.500l4 4",
  materials: "M5 3h10l4 4v14H5zM14 3v5h5M8 13h8M8 17h6",
  catalog: "M4 7h16l-1.500 13h-13zM8 7a4 4 0 0 1 8 0",
  library: "M4 4h5v16H4zM10 4h5v16h-5zM16.500 5l4-1 3 15-4 1z",
  shares: "M18 8a3 3 0 1 0-3-3M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.600 10.500l6.500-4M8.600 13.500l6.500 4",
  tags: "M12 3v5M12 8H6v5M12 8h6v5M3.500 13h5v6h-5zM15.500 13h5v6h-5z",
  questions: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.500 9.500a2.500 2.500 0 1 1 3.500 2.300c-.700.400-1 .900-1 1.700M12 17h.010",
  assessments: "M7 4h10v17H7zM10 2h4v4h-4zM10 13l2 2 3-4",
  tests: "M4 20h4L19 9a2.800 2.800 0 0 0-4-4L4 16zM13 20h7",
  "my-learning": "M4 5a2 2 0 0 1 2-2h14v15H6a2 2 0 0 0-2 2zm0 15a2 2 0 0 0 2 2h14v-4M10 7l5 3.500-5 3.500z",
  "learning-map": "M5 19a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM12 11a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM19 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM6.500 15.500l4-5M13.700 7.700l3.600-1.900",
  messages: "M4 5h16v11H9l-5 4zM8 9h8M8 12h5",
  children: "M9 10a3.500 3.500 0 1 0 0-7 3.500 3.500 0 0 0 0 7zM3 21v-3c0-3 2.500-5 6-5s6 2 6 5v3M17 13a2.500 2.500 0 1 0 0-5 2.500 2.500 0 0 0 0 5zM17 15.500c2.500 0 4 1.500 4 3.500v2",
  teaching: "M3 4h18v12H3zM7 13v-3M12 13V7M17 13v-4M8 21l4-5 4 5",
  tasks: "M5 4h14v17H5zM9 2h6v4H9zM8 11h8M8 15h5",
  reviews: "M12 3l2.700 5.600 6.300.900-4.500 4.300 1 6.200-5.500-2.900L6.500 20l1-6.200L3 9.500l6.300-.900z",
  reports: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  engine: "M4 6h10M18 6h2M4 12h2M10 12h10M4 18h8M16 18h4M16 8a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM8 14a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM14 20a2 2 0 1 0 0-4 2 2 0 0 0 0 4z",
  help: "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v6M12 7.500h.010",
  qna: "M4 4h12v9H9l-5 4zM19 9h1v11l-4-3h-5M8 8h4",
  password: "M6 11h12v10H6zM8 11V7a4 4 0 0 1 8 0v4",
  logout: "M15 4h4v16h-4M10 16l4-4-4-4M14 12H4",
};

export const Icon = ({ name }: { name: keyof typeof PATHS }) => (
  <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={PATHS[name]} /></svg>
);

type Name = Exclude<keyof typeof PATHS, "home" | "password" | "logout">;
export type Item = { key: Name; href: string };

const GROUP: Partial<Record<Name | "home", Key>> = {
  foundations: "g_org", schools: "g_org", levels: "g_org", transfers: "g_org", users: "g_people", classes: "g_people",
  "my-learning": "g_learn", "learning-map": "g_learn", children: "g_learn", teaching: "g_learn", tasks: "g_learn", reviews: "g_learn", messages: "g_learn", reports: "g_learn", engine: "g_learn",
  tests: "g_learn", library: "g_learn", materials: "g_learn", questions: "g_learn", assessments: "g_learn", tags: "g_learn", shares: "g_learn",
  creators: "g_money", catalog: "g_money", plans: "g_money", subscriptions: "g_money", invoices: "g_money", fees: "g_money", logs: "g_system", help: "g_system", qna: "g_system",
};

/** Menu yang boleh dilihat pengguna ini, mengikuti hak aksesnya. */
export function menuFor(me: Me): Item[] {
  const is = (...roles: string[]) => me.roles.some((r) => roles.includes(r.role));
  const staff = me.roles.some((r) => !["student", "parent"].includes(r.role));
  const read = (feature: string) => staff && me.permissions[feature]?.includes("R");
  const onlyTeacher = me.roles.every((r) => r.role === "teacher");
  const all: [Name, boolean | undefined][] = [
    ["foundations", read("foundations")], ["schools", read("schools")], ["levels", read("platform")],
    ["transfers", read("transfers")], ["users", read("users") && !onlyTeacher], ["classes", read("assignment")],
    ["my-learning", is("student")], ["learning-map", is("student")], ["children", is("parent")],
    ["teaching", is("teacher", "school_admin", "principal")], ["tasks", is("teacher", "school_admin", "principal")], ["reviews", is("teacher")],
    ["tests", is("student")], ["messages", is("student", "teacher")], ["reports", is("super_admin", "foundation", "teacher", "school_admin", "principal")], ["library", is("teacher", "school_admin", "principal")],
    ["materials", is("super_admin", "material_creator", "teacher", "school_admin", "principal")],
    ["questions", is("super_admin", "teacher", "school_admin", "principal")],
    ["assessments", is("teacher", "school_admin", "principal")], ["tags", is("super_admin")], ["engine", is("super_admin")],
    ["shares", is("foundation", "school_admin", "principal")],
    ["creators", is("super_admin", "material_creator")],
    ["catalog", is("super_admin", "material_creator", "foundation", "school_admin", "principal")],
    ["plans", is("super_admin")], ["subscriptions", read("subscription")],
    ["invoices", read("subscription") || is("parent")], ["fees", read("commission")], ["logs", read("activity_log")], ["help", true], ["qna", true],
  ];
  return all.filter(([, ok]) => ok).map(([key]) => ({ key, href: `/${key}` }));
}

/** Menu tetap: di samping pada layar lebar, di bawah pada HP. */
export function Nav({ small, footer }: { small: boolean; footer?: React.ReactNode }) {
  const { t } = useI18n();
  const path = usePathname();
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => { get<Me>("/auth/me").then(setMe).catch(() => {}); }, []);
  useEffect(() => { // menu panjang: tampilkan yang sedang dibuka
    document.querySelector(".nav [aria-current]")?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [me, path]);
  const items = me && !me.must_change_password ? menuFor(me) : [];
  return (
    <nav className="nav" aria-label="Menu">
      {[{ key: "home" as const, href: "/" }, ...items].map((i, n, all) => (
        <Fragment key={i.key}>
          {GROUP[i.key] && GROUP[i.key] !== GROUP[all[n - 1]?.key] && <p className="group">{t(GROUP[i.key]!)}</p>}
          <Link href={i.href} title={small ? t(i.key as Key) : undefined} aria-current={path === i.href ? "page" : undefined}>
            <Icon name={i.key} /><span>{t(i.key as Key)}</span>
          </Link>
        </Fragment>
      ))}
      {footer}
      <Link className="last" href="/password" title={small ? t("changeMine") : undefined}><Icon name="password" /><span>{t("changeMine")}</span></Link>
    </nav>
  );
}
