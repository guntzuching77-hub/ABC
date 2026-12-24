"use client";
import { useEffect, useState } from "react";
import { get, post } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, useList } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Transfer = {
  id: string; code: string; name: string; status: "pending" | "approved" | "rejected" | "cancelled"; note: string | null;
  from_name: string | null; to_name: string; requested_as: "platform" | "from"; from_at: string | null; to_at: string | null;
  created_at: string; updated_at: string; can_approve: boolean; can_reject: boolean; can_cancel: boolean;
};
type Org = { id: string; code: string; name: string; status: string; foundation_id?: string | null };

export default function Transfers() {
  const { t, error, lang } = useI18n();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [rows, setRows] = useState<Transfer[] | null>(null);
  const [schools, setSchools] = useState<Org[]>([]);
  const [foundations, setFoundations] = useState<Org[]>([]);
  const [form, setForm] = useState<{ school_id: string; to_code: string; note: string } | null>(null);
  const list = useList<Transfer>(rows ?? [], "pending");
  const isSuper = me?.roles.some((r) => r.role === "super_admin");

  const load = async () => {
    setRows(await get<Transfer[]>("/transfers"));
    setSchools(await get<Org[]>("/schools"));
  };
  useEffect(() => {
    if (me) run(async () => {
      await load();
      if (isSuper) setFoundations(await get<Org[]>("/foundations"));
    });
  }, [me]); // eslint-disable-line

  const when = (at: string) => new Date(at).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" });
  const side = (row: Transfer, at: string | null) => (
    <small className={at ? "agreed" : "muted"}>{at ? `✓ ${t("agreedAt")} ${when(at)}` : row.status === "pending" ? t("waiting") : "–"}</small>
  );
  const act = (row: Transfer, action: "approve" | "reject" | "cancel", ask: Key) => {
    if (window.confirm(`${row.name} → ${row.to_name}\n${t(ask)}`)) run(async () => {
      try { await post(`/transfers/${row.id}/${action}`); } finally { await load(); }
    });
  };
  const columns: Column<Transfer>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("school"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong>{r.note && <small>{r.note}</small>}</span> },
    { label: t("fromSide"), render: (r) => <span className="stamp">{r.from_name ?? t("independent")}{side(r, r.from_at)}</span> },
    { label: t("toSide"), render: (r) => <span className="stamp">{r.to_name}{side(r, r.to_at)}</span> },
    { label: t("h_status"), sort: "status", render: (r) => <span className={`badge ${r.status}`}>{t(`tr_${r.status}`)}</span> },
    { label: t("requested"), sort: "created", render: (r) => (
      <span className="stamp">{r.requested_as === "platform" ? "Super Admin" : r.from_name ?? r.name}<small>{when(r.created_at)}</small></span>
    ) },
    { label: t("h_actions"), render: (r) => (
      <div className="actions">
        {r.can_approve && <IconButton icon="on" tip={t("approve")} name={r.name} disabled={busy} onClick={() => act(r, "approve", "askApprove")} />}
        {r.can_reject && !r.can_cancel && <IconButton icon="cross" tip={t("reject")} name={r.name} danger disabled={busy} onClick={() => act(r, "reject", "askReject")} />}
        {r.can_cancel && <IconButton icon="cross" tip={t("cancelTransfer")} name={r.name} danger disabled={busy} onClick={() => act(r, "cancel", "askCancel")} />}
      </div>
    ) },
  ];
  const movable = schools.filter((s) => s.status === "active");
  const chosen = movable.find((s) => s.id === form?.school_id);

  return (
    <Shell title={t("transfers")} sub={t("transferSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {form ? (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          run(async () => { await post("/transfers", { ...form, note: form.note || null }); setForm(null); await load(); });
        }}>
          <h2>{t("askTransfer")}</h2>
          <label className="field">{t("school")}
            <select required value={form.school_id} onChange={(e) => setForm({ ...form, school_id: e.target.value })}>
              <option value="">{t("choose")}</option>
              {movable.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          </label>
          {isSuper ? (
            <label className="field">{t("toSide")}
              <select required value={form.to_code} onChange={(e) => setForm({ ...form, to_code: e.target.value })}>
                <option value="">{t("choose")}</option>
                {foundations.filter((f) => f.status === "active" && f.id !== chosen?.foundation_id).map((f) => <option key={f.id} value={f.code}>{f.name}</option>)}
              </select>
            </label>
          ) : (
            <>
              <Field label={t("toCode")} minLength={2} maxLength={30} value={form.to_code} onChange={(e) => setForm({ ...form, to_code: e.target.value })} />
              <p className="muted">{t("toCodeHint")}</p>
            </>
          )}
          <Field label={t("note")} required={false} maxLength={255} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
          <p className="muted">{t(isSuper ? "transferHintSuper" : "transferHint")}</p>
          <div className="actions">
            <button className="btn" disabled={busy}>{t("send")}</button>
            <button type="button" className="linkish" onClick={() => setForm(null)}>{t("close")}</button>
          </div>
        </form>
      ) : (
        <div className="card">
          <div className="toolbar">
            <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} />
            <select aria-label={t("h_status")} value={list.status} onChange={(e) => list.setStatus(e.target.value)}>
              {(["pending", "approved", "rejected", "cancelled"] as const).map((s) => <option key={s} value={s}>{t(`tr_${s}`)}</option>)}
              <option value="">{t("allStatus")}</option>
            </select>
            <button type="button" className="btn small-btn" onClick={() => setForm({ school_id: "", to_code: "", note: "" })}>{t("addNew")}</button>
          </div>
          {rows && <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page}
            size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid="transfer" />}
        </div>
      )}
    </Shell>
  );
}
