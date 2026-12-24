"use client";
import { useEffect, useState } from "react";
import { get } from "./api";
import { Key, useI18n } from "./i18n";
import { Column, DataTable, useList } from "./table";
import { Alert, useAction } from "./ui";

type Row = { id: string; code: string; name: string; foundation: string | null; classes: number } &
  Record<"student" | "teacher" | "parent" | "school_admin" | "principal", number>;
type Data = Record<"foundations" | "foundations_inactive" | "schools" | "schools_inactive" | "users" | "teachers" | "students", number> & { per_school: Row[] };

/** Ringkasan Super Admin (semua) dan yayasan (sekolahnya). Hanya angka, tanpa data pribadi. */
export function Dashboard({ all }: { all: boolean }) {
  const { t, error, lang } = useI18n();
  const { code, run } = useAction();
  const [data, setData] = useState<Data | null>(null);
  const list = useList<Row>(data?.per_school ?? []);
  useEffect(() => { run(async () => setData(await get<Data>("/dashboard"))); }, []); // eslint-disable-line

  if (!data) return <Alert>{code && error(code)}</Alert>;
  const n = (v: number) => v.toLocaleString(lang);
  const stats: [Key, number, number?][] = [
    ...(all ? [["foundations", data.foundations, data.foundations_inactive] as [Key, number, number]] : []),
    ["schools", data.schools, data.schools_inactive], ["users", data.users], ["teachers", data.teachers], ["students", data.students],
  ];
  const count = (key: Exclude<keyof Row, "id" | "code" | "name" | "foundation">, label: Key): Column<Row> =>
    ({ label: t(label), sort: key, render: (r) => n(r[key]) });
  const columns: Column<Row>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("school"), sort: "name", render: (r) => <strong>{r.name}</strong> },
    ...(all ? [{ label: t("foundation"), sort: "foundation", render: (r: Row) => r.foundation ?? t("independent") }] : []),
    count("student", "students"), count("teacher", "teachers"), count("parent", "role_parent"),
    count("principal", "role_principal"), count("school_admin", "role_school_admin"), count("classes", "classes"),
  ];
  return (
    <>
      <dl className="stats">
        {stats.map(([label, value, off]) => (
          <div className="stat" key={label} data-testid={`stat-${label}`}>
            <dt>{t(label)}</dt>
            <dd>{n(value)}</dd>
            {!!off && <small>+ {n(off)} {t("inactive").toLowerCase()}</small>}
          </div>
        ))}
      </dl>
      <div className="card">
        <h2>{t("perSchool")}</h2>
        <div className="toolbar">
          <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} />
        </div>
        <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page}
          size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid="per-school" />
        <p className="muted small">{t("activeOnly")}</p>
      </div>
    </>
  );
}
