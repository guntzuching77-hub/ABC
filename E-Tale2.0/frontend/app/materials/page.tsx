"use client";
import { useState } from "react";
import { get, post, remove } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, Filter, FormButtons, money, Page, ReasonForm, Search, useDates, usePaged, useSkills } from "../../lib/kit";
import { Material, MaterialEditor, MaterialRow, MaterialView } from "../../lib/material";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, StatusFilter } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

const STATES = ["draft", "submitted", "approved", "published", "rejected"] as const;

export default function Materials() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const skills = useSkills();
  const [me] = useMe();
  const is = (role: string) => !!me?.roles.some((r) => r.role === role);
  const list = usePaged<MaterialRow, Page<MaterialRow> & { can_create: boolean }>("/materials", { key: "updated", desc: true }, { active: "active" }, !!me);
  const [open, setOpen] = useState<{ row: Material | null; mode: "view" | "edit" | "reject" | "share"; fresh?: boolean } | null>(null);
  const [school, setSchool] = useState("");
  const [told, setTold] = useState("");
  const show = (id: string, mode: "view" | "edit" | "reject" | "share") => run(async () => setOpen({ row: await get<Material>(`/materials/${id}`), mode }));
  const act = (f: () => Promise<Material | void>) => run(async () => {
    try { const row = await f(); if (row && open) setOpen({ row, mode: "view" }); } finally { await list.load(); }
  });
  const go = (r: MaterialRow, action: string, data?: unknown, ask?: Key) => { if (!ask || window.confirm(`${r.name}\n${t(ask)}`)) act(() => post<Material>(`/materials/${r.id}/${action}`, data)); };
  const buttons = (r: MaterialRow) => <>
    {r.can_edit && <IconButton icon="edit" tip={t("edit")} name={r.name} onClick={() => show(r.id, "edit")} />}
    {r.can_submit && <IconButton icon="send" tip={t(r.owner === "platform" ? "submitOwn" : "submit")} name={r.name} disabled={busy} onClick={() => go(r, "submit", undefined, r.owner === "platform" ? undefined : "askSubmit")} />}
    {r.can_withdraw && <IconButton icon="down" tip={t("withdrawDraft")} name={r.name} disabled={busy} onClick={() => go(r, "withdraw")} />}
    {r.can_review && <IconButton icon="on" tip={t("approvePublish")} name={r.name} disabled={busy} onClick={() => go(r, "approve", { publish: true }, "askPublish")} />}
    {r.can_publish && <IconButton icon="on" tip={t("publish")} name={r.name} disabled={busy} onClick={() => go(r, "publish")} />}
    {(r.can_review || r.can_publish) && <IconButton icon="cross" tip={t("reject")} name={r.name} danger onClick={() => show(r.id, "reject")} />}
  </>;
  const columns: Column<MaterialRow>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("title"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.owner_name}</small></span> },
    { label: t("skill"), render: (r) => <span className="stamp">{t(`sk_${r.skill}` as Key)}<small>{r.subcompetency} · {t("difficulty")} {r.difficulty}</small></span> },
    ...(is("super_admin") || is("material_creator") ? [{ label: t("price"), render: (r: MaterialRow) => (r.owner === "creator" ? money(r.price) : "–") }] : []),
    { label: t("h_status"), render: (r) => <span className="stamp"><Badge kind={r.status}>{t(`ms_${r.status}` as Key)}</Badge>
      {r.status !== "published" && r.has_live && <small>{t("oldStillLive")}</small>}{r.active === "inactive" && <small>{t("inactive")}</small>}
      {r.is_standard && <small>{t("standard")}</small>}{r.is_promoted && <small>{t("promoted_")}</small>}{r.reject_reason && <small>{t("rejectedBecause")}: {r.reject_reason}</small>}</span> },
    { label: t("h_updated"), sort: "updated", render: (r) => <span className="stamp">{r.updated_by ?? t("system")}<small>{time(r.updated_at)}</small></span> },
    { label: t("h_actions"), render: (r) => (
      <div className="actions">
        <IconButton icon="view" tip={t("open")} name={r.name} onClick={() => show(r.id, "view")} />
        {buttons(r)}
        {is("super_admin") && r.has_live && r.owner === "platform" && <IconButton icon="school" tip={t(r.is_standard ? "unsetStandard" : "setStandard")} name={r.name} disabled={busy} onClick={() => go(r, "flags", { is_standard: !r.is_standard })} />}
        {is("super_admin") && r.has_live && r.owner === "creator" && <IconButton icon="star" tip={t(r.is_promoted ? "unsetPromo" : "setPromo")} name={r.name} disabled={busy} onClick={() => go(r, "flags", { is_promoted: !r.is_promoted })} />}
        {is("school_admin") && r.owner === "school" && r.has_live && r.active === "active" && <IconButton icon="share" tip={t("shareIt")} name={r.name} onClick={() => { setSchool(""); show(r.id, "share"); }} />}
        {r.can_flag && r.has_live && <IconButton icon={r.active === "active" ? "off" : "on"} tip={t(r.active === "active" ? "deactivate" : "activate")} name={r.name} disabled={busy}
          onClick={() => go(r, "flags", { status: r.active === "active" ? "inactive" : "active" }, r.active === "active" ? "askOffMaterial" : undefined)} />}
        {r.can_delete && <IconButton icon="trash" tip={t("del")} name={r.name} danger disabled={busy} onClick={() => { if (window.confirm(`${r.name}: ${t("confirmDelete")}`)) act(() => remove(`/materials/${r.id}`)); }} />}
      </div>
    ) },
  ];
  const row = open?.row;
  return (
    <Shell title={t("materials")} sub={t("materialsSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{(code || list.code) && error(code || list.code)}</Alert>
      {told && <p className="ok" role="status">{told}</p>}
      {open?.mode === "edit" ? <MaterialEditor key={row?.id ?? "new"} start={row ?? null} justSaved={open.fresh} priced={is("material_creator") && (!row || row.owner === "creator")}
          onSaved={(saved) => { setOpen({ row: saved, mode: "edit", fresh: !row }); list.load().catch(() => {}); }} onClose={() => setOpen(null)} />
        : open?.mode === "reject" && row ? <ReasonForm title={`${t("reject")}: ${row.name}`} onClose={() => setOpen(null)}
            onSend={async (reason) => { await post(`/materials/${row.id}/reject`, { reason }); setOpen(null); await list.load(); }} />
        : open?.mode === "share" && row ? (
          <form className="card form" onSubmit={(e) => { e.preventDefault(); run(async () => { await post("/shares", { material_id: row.id, to_code: school }); setTold(t("shareSent")); setOpen(null); }); }}>
            <h2>{t("shareIt")}: {row.name}</h2>
            <Field label={t("schoolCode")} minLength={2} maxLength={30} value={school} onChange={(e) => setSchool(e.target.value)} />
            <p className="muted">{t("shareHint")}</p>
            <FormButtons busy={busy} label={t("send")} onClose={() => setOpen(null)} />
          </form>
        ) : open && row ? <MaterialView row={row}><div className="actions">{buttons(row)}<button type="button" className="linkish" onClick={() => setOpen(null)}>{t("close")}</button></div></MaterialView>
        : (
          <div className="card">
            <div className="toolbar">
              <Search value={list.filters.q ?? ""} onChange={(v) => list.set("q", v)} />
              <Filter label={t("skill")} value={list.filters.skill ?? ""} onChange={(v) => list.set("skill", v)} options={skills} all={t("allSkills")} />
              <Filter label={t("h_status")} value={list.filters.status ?? ""} onChange={(v) => list.set("status", v)} options={STATES.map((s) => [s, t(`ms_${s}`)] as const)} all={t("allStatus")} />
              {is("super_admin") && <Filter label={t("owner")} value={list.filters.owner ?? ""} onChange={(v) => list.set("owner", v)} options={[["platform", "E-TALE"], ["creator", t("role_material_creator")]]} all={t("allOwners")} />}
              <StatusFilter value={list.filters.active ?? ""} onChange={(v) => list.set("active", v)} />
              {list.data?.can_create && <button type="button" className="btn small-btn" onClick={() => { setTold(""); setOpen({ row: null, mode: "edit" }); }}>{t("addNew")}</button>}
            </div>
            <DataTable columns={columns} testid="material" {...list.table} />
            {list.data && !list.data.can_create && !is("principal") && <p className="muted">{t("teacherMaterialsOff")}</p>}
          </div>
        )}
    </Shell>
  );
}
