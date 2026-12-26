"use client";
import { useEffect, useState } from "react";
import { get } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, money, Pick, SKILLS, Skill, Tabs, today, useDates } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { Column, DataTable, useList } from "../../lib/table";
import { Alert, Shell, useAction } from "../../lib/ui";

type Tab = "platform" | "foundation" | "school" | "operations";
type Marks = Record<Skill, number | null>;
type Counts = { scores: Marks; assessments: number; mastered: number; done: number; late: number; open: number };
type Trend = { month: string; scores: Marks }[];
type Used = { id: string; code: string; name: string; skill: string; given: number; opened: number; done: number }[];
type People = Record<"student" | "teacher" | "parent" | "school_admin" | "principal", number>;
type Money = { billed: number; paid: number; overdue: number; commission: number };
type Compared = Money & { id: string; code: string; name: string; scores: Marks; change: Marks; done: number; late: number; open: number; mastered: number; users: People; active: People };
type SchoolData = { school: { name: string }; summary: Counts & { students: number }; classes: (Counts & { id: string; name: string; students: number })[]; trend: Trend;
  students: (Counts & { id: string; code: string; name: string; class: string | null })[]; materials?: Used;
  teachers?: { id: string; code: string; name: string; tasks: number; assessments: number; reviews: number; messages: number; recommendations: number; last_seen: string | null }[] };
type FoundationData = { schools: Compared[]; shared: Money; trend: Trend; money: Money };
type Operations = Compared & { school: { name: string }; fees: { billed: number; paid: number; overdue: number;
  items: { id: string; code: string; student_code: string; student: string; total: number; due_on: string; status: "open" | "overdue" | "paid" }[] } };
type Platform = { mrr: number; income: number; renewal: { due: number; kept: number; rate: number | null }; expiring: number; buyers: { schools: number; licenses: number; of: number };
  products: { name: string; schools: number }[]; completion: { rate: number | null }; mastery: { rate: number | null }; active: People; users: People; teacher_actions: Record<string, number>;
  trend: Trend; schools: Compared[]; materials: Used };

const ROLES = ["student", "teacher", "parent", "school_admin", "principal"] as const;
type Named = { id: string; code: string; name: string };

/** Tabel laporan: cari, urutkan, dan paging yang sama dengan daftar lain. */
function Table<T extends Named>({ title, rows, columns, testid }: { title: string; rows: T[]; columns: Column<T>[]; testid: string }) {
  const { t } = useI18n();
  const list = useList<T>(rows, "");
  return (
    <div className="card"><h2>{title}</h2>
      {rows.length > 10 && <div className="toolbar"><input type="search" aria-label={`${t("findCode")}: ${title}`} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} /></div>}
      <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page} size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid={testid} />
    </div>
  );
}

function useColumns() {
  const { t } = useI18n();
  const marks = <T extends { scores: Marks; change?: Marks }>(): Column<T>[] => SKILLS.map((s) => ({ label: t(`sk_${s}`), render: (r) => {
    const change = r.change?.[s];
    return <>{r.scores[s] ?? "–"}{!!change && <small className={change < 0 ? "duelate" : "agreed"} title={t("versusBefore")}> ({change > 0 ? "+" : ""}{change})</small>}</>;
  } }));
  const count = <T,>(key: keyof T & string, label: Key, show: (n: number) => React.ReactNode = (n) => n): Column<T> => ({ label: t(label), sort: key, render: (r) => show(r[key] as number) });
  const name = <T extends Named>(label: Key): Column<T> => ({ label: t(label), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.code}</small></span> });
  return { marks, count, name };
}

function TrendTable({ rows }: { rows: Trend }) {
  const { t } = useI18n();
  const { month } = useDates();
  return <div className="card"><h2>{t("trend6")}</h2><div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}><table className="data">
    <thead><tr><th>{t("period")}</th>{SKILLS.map((s) => <th key={s}>{t(`sk_${s}`)}</th>)}</tr></thead>
    <tbody>{rows.map((r) => <tr key={r.month}><td data-label={t("period")}>{month(`${r.month}-01`)}</td>{SKILLS.map((s) => <td key={s} data-label={t(`sk_${s}`)}>{r.scores[s] ?? "–"}</td>)}</tr>)}</tbody></table></div></div>;
}

const Stats = ({ items }: { items: (readonly [string, React.ReactNode, string?])[] }) => (
  <dl className="stats">{items.map(([k, v, note]) => <div className="stat" key={k}><dt>{k}</dt><dd>{v}</dd>{note && <dd className="note">{note}</dd>}</div>)}</dl>
);

function Materials({ rows }: { rows: Used }) {
  const { t } = useI18n();
  const { count, name } = useColumns();
  return <Table title={t("perMaterial")} rows={rows} testid="used" columns={[name("title"), { label: t("skill"), sort: "skill", render: (r) => t(`sk_${r.skill}` as Key) }, count("given", "given"), count("opened", "openedCount"), count("done", "completedBy")]} />;
}

function Averages({ scores }: { scores: Marks }) {
  const { t } = useI18n();
  return <div className="card"><h2>{t("averages")}</h2><dl className="facts">{SKILLS.map((s) => <div key={s}><dt>{t(`sk_${s}`)}</dt><dd>{scores[s] ?? "–"}</dd></div>)}</dl></div>;
}

function SchoolReport({ data }: { data: SchoolData }) {
  const { t } = useI18n();
  const { time } = useDates();
  const { marks, count, name } = useColumns();
  const counts = <T extends Counts>() => [count<T>("assessments", "assessmentsDone"), count<T>("mastered", "masteredCount"), count<T>("done", "doneMaterials"), count<T>("late", "late")];
  const s = data.summary;
  return <>
    <Stats items={[[t("students"), s.students], [t("assessmentsDone"), s.assessments], [t("masteredCount"), s.mastered], [t("doneMaterials"), s.done], [t("late"), s.late]]} />
    <Averages scores={s.scores} />
    <Table title={t("perClass")} testid="report-class" rows={data.classes.map((c) => ({ ...c, code: "" }))} columns={[name("className"), count("students", "students"), ...marks<Counts & Named & { students: number }>(), ...counts<Counts & Named & { students: number }>()]} />
    <Table title={t("perStudent")} testid="report-student" rows={data.students} columns={[name("student"), { label: t("className"), sort: "class", render: (r) => r.class ?? "–" }, ...marks<SchoolData["students"][number]>(), ...counts<SchoolData["students"][number]>()]} />
    <TrendTable rows={data.trend} />
    {data.teachers && <Table title={t("perTeacher")} testid="report-teacher" rows={data.teachers} columns={[name("teachers"), count("tasks", "h_tasks"), count("assessments", "assessmentsDone"), count("reviews", "h_reviews"),
      count("messages", "h_messages"), count("recommendations", "h_recommendations"), { label: t("lastSeen"), sort: "last_seen", render: (r) => (r.last_seen ? time(r.last_seen) : t("neverSeen")) }]} />}
    {data.materials && <Materials rows={data.materials} />}
  </>;
}

function useActive() {
  const { t } = useI18n();
  return (users: People, active: People) => ROLES.map((r) => [t(`role_${r}`), active[r], `${t("ofRegistered")} ${users[r]}`] as const);
}

function Compare({ rows, title, withMoney }: { rows: Compared[]; title: string; withMoney: boolean }) {
  const { t } = useI18n();
  const { marks, count, name } = useColumns();
  return <>
    <Table title={title} testid="report-school" rows={rows} columns={[name("school"), ...marks<Compared>(), count("mastered", "masteredCount"), count("done", "doneMaterials"), count("late", "late")]} />
    <Table title={t("activeUsers")} testid="report-active" rows={rows} columns={[name("school"), ...ROLES.map((r): Column<Compared> => ({ label: t(`role_${r}`), render: (x) => `${x.active[r]} / ${x.users[r]}` }))]} />
    {withMoney && <Table title={t("g_money")} testid="report-money" rows={rows} columns={[name("school"), count("billed", "billed", money), count("paid", "paidSum", money), count("overdue", "arrears", money), count("commission", "schoolCommission", money)]} />}
  </>;
}

function FoundationReport({ data }: { data: FoundationData }) {
  const { t } = useI18n();
  const m = data.money;
  return <>
    <Stats items={[[t("schools"), data.schools.length], [t("billed"), money(m.billed)], [t("paidSum"), money(m.paid)], [t("arrears"), money(m.overdue)], [t("schoolCommission"), money(m.commission)]]} />
    {data.shared.billed > 0 && <p className="muted">{t("sharedInvoices")}: {money(data.shared.billed)}</p>}
    <Compare rows={data.schools} title={t("rp_foundation")} withMoney />
    <TrendTable rows={data.trend} />
  </>;
}

function OperationsReport({ data }: { data: Operations }) {
  const { t } = useI18n();
  const { day } = useDates();
  const active = useActive();
  return <>
    <h2 className="part">{t("activeUsers")}</h2><Stats items={active(data.users, data.active)} />
    <h2 className="part">{t("g_learn")}</h2><Stats items={[[t("doneMaterials"), data.done], [t("late"), data.late], [t("openMaterials"), data.open], [t("masteredCount"), data.mastered]]} />
    <h2 className="part">{t("g_money")}</h2><Stats items={[[t("billed"), money(data.billed)], [t("paidSum"), money(data.paid)], [t("arrears"), money(data.overdue)], [t("schoolCommission"), money(data.commission)]]} />
    <Table title={t("studentPayments")} testid="report-fee" rows={data.fees.items.map((i) => ({ ...i, name: i.student }))} columns={[{ label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
      { label: t("student"), sort: "name", render: (r) => <span className="stamp"><strong>{r.student}</strong><small>{r.student_code}</small></span> },
      { label: t("billed"), sort: "total", render: (r) => money(r.total) }, { label: t("dueOn"), sort: "due_on", render: (r) => day(r.due_on) },
      { label: t("h_status"), sort: "status", render: (r) => <Badge kind={r.status === "paid" ? "active" : r.status}>{t(`fee_${r.status}`)}</Badge> }]} />
  </>;
}

function PlatformReport({ data }: { data: Platform }) {
  const { t } = useI18n();
  const active = useActive();
  const rate = (n: number | null) => (n === null ? "–" : `${n}%`);
  const acts = ([["create_task", "h_tasks"], ["create_assessment", "assessmentsDone"], ["score_answer", "h_reviews"], ["send_message", "h_messages"], ["create_recommendation", "h_recommendations"]] as const);
  return <>
    <Stats items={[[t("mrr"), money(data.mrr)], [t("income"), money(data.income)], [t("renewal"), rate(data.renewal.rate), `${data.renewal.kept} / ${data.renewal.due}`], [t("expiring"), data.expiring],
      [t("buyers"), data.buyers.schools, `${t("ofRegistered")} ${data.buyers.of}`], [t("completionRate"), rate(data.completion.rate)], [t("masteryRate"), rate(data.mastery.rate)]]} />
    <h2 className="part">{t("activeUsers")}</h2><Stats items={active(data.users, data.active)} />
    <h2 className="part">{t("teacherActions")}</h2><Stats items={acts.map(([k, label]) => [t(label), data.teacher_actions[k] ?? 0] as const)} />
    {data.products.length > 0 && <div className="card"><h2>{t("topProducts")}</h2><ul className="history">{data.products.map((p) => <li key={p.name}>{p.name}: {p.schools} {t("schools").toLowerCase()}</li>)}</ul></div>}
    <Compare rows={data.schools} title={t("topSchools")} withMoney={false} />
    <Materials rows={data.materials} />
    <TrendTable rows={data.trend} />
  </>;
}

export default function Reports() {
  const { t, error, lang } = useI18n();
  const { code, run } = useAction();
  const [me] = useMe();
  const now = today();
  const [kind, setKind] = useState<"month" | "year">("month");
  const [month, setMonth] = useState(now.slice(0, 7));
  const [chosen, setChosen] = useState<Tab | "">("");
  const [schools, setSchools] = useState<Named[]>([]);
  const [school, setSchool] = useState("");
  const [data, setData] = useState<{ tab: Tab; body: unknown } | null>(null);
  const is = (...roles: string[]) => !!me?.roles.some((r) => roles.includes(r.role));
  const tabs: Tab[] = [...(is("super_admin") ? ["platform" as const] : []), ...(is("foundation") ? ["foundation" as const] : []),
    ...(is("teacher", "school_admin", "principal", "foundation") ? ["school" as const] : []), ...(is("school_admin", "principal") ? ["operations" as const] : [])];
  const tab = chosen || tabs[0];
  const abroad = tab === "school" && !is("teacher", "school_admin", "principal"); // yayasan memilih sekolahnya
  useEffect(() => { if (is("foundation")) get<Named[]>("/schools").then((s) => { setSchools(s); setSchool(s[0]?.id ?? ""); }).catch(() => {}); }, [me]); // eslint-disable-line
  const period = kind === "month" ? month : month.slice(0, 4);
  const query = `period=${period}${abroad && school ? `&school_id=${school}` : ""}`;
  useEffect(() => {
    if (!tab || (abroad && !school) || !month) return;
    let stale = false;
    run(async () => { const body = await get(`/reports/${tab}?${query}`); if (!stale) setData({ tab, body }); });
    return () => { stale = true; };
  }, [tab, query]); // eslint-disable-line
  const years = Array.from({ length: 6 }, (_, i) => String(Number(now.slice(0, 4)) - i));
  const months = Array.from({ length: 12 }, (_, i) => String(i + 1).padStart(2, "0"));
  return (
    <Shell title={t("reports")} sub={t("reportsSub")} back={{ href: "/", label: t("back") }}>
      {tabs.length > 1 && <Tabs value={tab} onChange={setChosen} items={tabs.map((x) => [x, t(`rp_${x}`)] as const)} />}
      <div className="card"><div className="toolbar">
        {abroad && <select aria-label={t("school")} value={school} onChange={(e) => setSchool(e.target.value)}>{schools.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</select>}
        <select aria-label={t("period")} value={kind} onChange={(e) => setKind(e.target.value as "month")}><option value="month">{t("thisMonth")}</option><option value="year">{t("thisYear")}</option></select>
        {kind === "month" && <select aria-label={t("thisMonth")} value={month.slice(5)} onChange={(e) => setMonth(`${month.slice(0, 4)}-${e.target.value}`)}>
          {months.map((m) => <option key={m} value={m}>{new Date(2026, Number(m) - 1, 1).toLocaleDateString(lang, { month: "long" })}</option>)}</select>}
        <select aria-label={t("year")} value={month.slice(0, 4)} onChange={(e) => setMonth(`${e.target.value}-${month.slice(5)}`)}>{years.map((y) => <option key={y}>{y}</option>)}</select>
        {tab && (!abroad || school) && <>
          <a className="linkish" href={`/api/reports/${tab}/export?${query}&format=xlsx`}>{t("excel")}</a>
          <a className="linkish" href={`/api/reports/${tab}/export?${query}&format=pdf`}>{t("pdf")}</a>
        </>}
      </div></div>
      <Alert>{code && error(code)}</Alert>
      {data?.tab === tab && !code && <>
        {tab === "platform" && <PlatformReport data={data.body as Platform} />}
        {tab === "foundation" && <FoundationReport data={data.body as FoundationData} />}
        {tab === "school" && <SchoolReport data={data.body as SchoolData} />}
        {tab === "operations" && <OperationsReport data={data.body as Operations} />}
      </>}
    </Shell>
  );
}
