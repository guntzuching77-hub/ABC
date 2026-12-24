"use client";
import { useEffect, useState } from "react";
import { get, patch, post, remove } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, Filter, FormButtons, Listing, Pick, Skill, Tabs, Tag, useSkills } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Sub = Stamps & { id: string; code: string; name: string; skill: Skill; is_draft: boolean; status: string; objectives: number; in_use: boolean };
type Objective = Tag & Stamps & { status: string; in_use: boolean };
type Row = Stamps & { id: string; code: string; name: string; skill: Skill; is_draft: boolean; status: string; in_use: boolean; objectives?: number; subcompetency?: string };

/** MAT-02: daftar kompetensi. Yang masih draf menunggu pengesahan ahli bahasa Inggris. */
export default function Tags() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const skills = useSkills();
  const [me] = useMe();
  const [tab, setTab] = useState<"subcompetencies" | "objectives">("subcompetencies");
  const [subs, setSubs] = useState<Sub[] | null>(null);
  const [objectives, setObjectives] = useState<Objective[] | null>(null);
  const [skill, setSkill] = useState("");
  const [form, setForm] = useState<{ id?: string; name: string; skill: string; sub: string } | null>(null);
  const load = async () => {
    const [a, b] = await Promise.all([get<Sub[]>("/subcompetencies"), get<Objective[]>("/objectives")]);
    setSubs(a); setObjectives(b);
  };
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  const act = (f: () => Promise<unknown>) => run(async () => { try { await f(); } finally { await load(); } });
  const isSub = tab === "subcompetencies";
  const rows: Row[] | null = isSub ? subs : objectives;
  const columns: Column<Row>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("name"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong>{r.subcompetency && <small>{r.subcompetency}</small>}</span> },
    { label: t("skill"), sort: "skill", render: (r) => t(`sk_${r.skill}` as Key) },
    ...(isSub ? [{ label: t("objectives"), sort: "objectives", render: (r: Row) => r.objectives }] : []),
    { label: t("validation"), sort: "is_draft", render: (r) => <Badge kind={r.is_draft ? "pending" : "active"}>{t(r.is_draft ? "tagDraft" : "tagValid")}</Badge> },
    { label: t("h_status"), sort: "status", render: (r) => <Badge kind={r.status}>{t(r.status as "active")}</Badge> },
    { label: t("h_actions"), render: (r) => (
      <div className="actions">
        <IconButton icon="edit" tip={t("edit")} name={r.name} onClick={() => setForm({ id: r.id, name: r.name, skill: r.skill, sub: "" })} />
        <IconButton icon="star" tip={t(r.is_draft ? "markValid" : "markDraft")} name={r.name} disabled={busy} onClick={() => act(() => patch(`/${tab}/${r.id}`, { is_draft: !r.is_draft }))} />
        <IconButton icon={r.status === "active" ? "off" : "on"} tip={t(r.status === "active" ? "deactivate" : "activate")} name={r.name} disabled={busy}
          onClick={() => act(() => patch(`/${tab}/${r.id}`, { status: r.status === "active" ? "inactive" : "active" }))} />
        {!r.in_use && <IconButton icon="trash" tip={t("del")} name={r.name} danger disabled={busy} onClick={() => { if (window.confirm(`${r.name}: ${t("confirmDelete")}`)) act(() => remove(`/${tab}/${r.id}`)); }} />}
      </div>
    ) },
  ];
  return (
    <Shell title={t("tags")} sub={t("tagsSub")} back={{ href: "/", label: t("back") }}>
      <Tabs value={tab} onChange={(v) => { setTab(v); setForm(null); }} items={[["subcompetencies", t("subcompetencies")], ["objectives", t("objectives")]]} />
      <Alert>{code && error(code)}</Alert>
      {form ? (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            if (form.id) await patch(`/${tab}/${form.id}`, { name: form.name });
            else await post(`/${tab}`, isSub ? { name: form.name, skill: form.skill } : { name: form.name, subcompetency_id: form.sub });
            setForm(null);
          });
        }}>
          <h2>{form.id ? t("edit") : t(isSub ? "newSubcompetency" : "newObjective")}</h2>
          {!form.id && <Pick label={t("skill")} required empty={t("choose")} value={form.skill} options={skills} onChange={(v) => setForm({ ...form, skill: v, sub: "" })} />}
          {!form.id && !isSub && <Pick label={t("subcompetency")} required empty={t("choose")} value={form.sub} disabled={!form.skill}
            options={(subs ?? []).filter((s) => s.skill === form.skill && s.status === "active").map((s) => [s.id, s.name] as const)} onChange={(sub) => setForm({ ...form, sub })} />}
          <Field label={t("name")} minLength={3} maxLength={isSub ? 120 : 255} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <FormButtons busy={busy} onClose={() => setForm(null)} />
        </form>
      ) : <Listing key={tab} testid="tag" rows={rows && rows.filter((r) => !skill || r.skill === skill)} columns={columns} start="active"
        statuses={[["active", t("active")], ["inactive", t("inactive")]]} extra={<Filter label={t("skill")} value={skill} onChange={setSkill} options={skills} all={t("allSkills")} />}
        onAdd={() => setForm({ name: "", skill, sub: "" })} />}
      <p className="muted">{t("tagsNote")}</p>
    </Shell>
  );
}
