"use client";
import { useEffect, useState } from "react";
import { get, patch, post, remove } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import type { Level } from "../../lib/levels";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, StatusFilter, useList, useStampColumns } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Form = { id?: string; code: string; name: string; from: string; to: string };
const EMPTY: Form = { code: "", name: "", from: "", to: "" };

export default function Levels() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [rows, setRows] = useState<Level[] | null>(null);
  const [form, setForm] = useState<Form | null>(null);
  const list = useList<Level>(rows ?? []);
  const stampColumns = useStampColumns<Level>();
  const may = (letter: string) => me?.permissions.platform?.includes(letter);
  const load = async () => setRows(await get<Level[]>("/levels"));
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line

  const columns: Column<Level>[] = [
    { label: t("h_code"), sort: "code", render: (l) => <span className="mono">{l.code}</span> },
    { label: t("name"), sort: "name", render: (l) => <strong>{l.name}</strong> },
    { label: t("grade"), sort: "grade_from", render: (l) => (l.grade_from ? `${l.grade_from}–${l.grade_to}` : t("noGrade")) },
    { label: t("h_status"), sort: "status", render: (l) => <span className={`badge ${l.status}`}>{t(l.status)}</span> },
    ...stampColumns,
    ...(may("U") ? [{ label: t("h_actions"), render: (l: Level) => (
      <div className="actions">
        <IconButton icon="edit" tip={t("edit")} name={l.name} onClick={() => setForm({
          id: l.id, code: l.code, name: l.name, from: String(l.grade_from ?? ""), to: String(l.grade_to ?? "") })} />
        <IconButton icon={l.status === "active" ? "off" : "on"} tip={t(l.status === "active" ? "deactivate" : "activate")} name={l.name}
          disabled={busy} onClick={() => {
            if (l.status === "inactive" || window.confirm(`${l.name}: ${t("deactivate")}?`)) run(async () => {
              await post(`/levels/${l.id}/status`, { status: l.status === "active" ? "inactive" : "active" });
              await load();
            });
          }} />
        {l.in_use === false && <IconButton icon="trash" tip={t("del")} name={l.name} danger disabled={busy} onClick={() => {
          if (window.confirm(`${l.name}: ${t("confirmDelete")}`)) run(async () => {
            try { await remove(`/levels/${l.id}`); } finally { await load(); }
          });
        }} />}
      </div>
    ) }] : []),
  ];

  const grade = (key: "from" | "to") => (
    <label className="field">{t(key === "from" ? "gradeFrom" : "gradeTo")}
      <select value={form![key]} onChange={(e) => setForm({ ...form!, [key]: e.target.value })}>
        <option value="">{t("noGrade")}</option>
        {Array.from({ length: 12 }, (_, i) => <option key={i + 1}>{i + 1}</option>)}
      </select>
    </label>
  );

  return (
    <Shell title={t("levels")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {form ? (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const data = { name: form.name, grade_from: form.from ? Number(form.from) : null, grade_to: form.to ? Number(form.to) : null };
            if (form.id) await patch(`/levels/${form.id}`, data);
            else await post("/levels", { ...data, code: form.code });
            setForm(null);
            await load();
          });
        }}>
          <h2>{form.id ? `${t("edit")}: ${form.code}` : t("addLevel")}</h2>
          {!form.id && <Field label={t("orgCode")} placeholder="S1" maxLength={10} pattern="[A-Za-z0-9\-]+" value={form.code}
            onChange={(e) => setForm({ ...form, code: e.target.value })} />}
          <Field label={t("name")} minLength={2} maxLength={60} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <div className="grid2">{grade("from")}{grade("to")}</div>
          <p className="muted">{t("gradeHint")}</p>
          <div className="actions">
            <button className="btn" disabled={busy}>{t("saveChanges")}</button>
            <button type="button" className="linkish" onClick={() => setForm(null)}>{t("close")}</button>
          </div>
        </form>
      ) : (
        <div className="card">
          <div className="toolbar">
            <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} />
            <StatusFilter value={list.status} onChange={list.setStatus} />
            {may("C") && <button type="button" className="btn small-btn" onClick={() => setForm(EMPTY)}>{t("addNew")}</button>}
          </div>
          {rows && <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page}
            size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid="level" />}
        </div>
      )}
    </Shell>
  );
}
