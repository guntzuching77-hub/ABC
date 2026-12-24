"use client";
import { useEffect, useState } from "react";
import { get, patch, post, remove } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Area, Badge, FormButtons, Listing, money, Pick, Tabs, today, useDates } from "../../lib/kit";
import { useLevels } from "../../lib/levels";
import { Plan, Rates, useCycles } from "../../lib/rates";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps, useStampColumns } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Promo = Stamps & { id: string; code: string; name: string; applies_to: "subscription" | "learning"; kind: "percent" | "amount" | "months"; value: number;
  cycle: string | null; area: string | null; level: string | null; valid_from: string; valid_to: string; status: string; in_use: boolean };

/** Aksi aktif/nonaktif dan hapus yang sama untuk paket dan promo. */
function RowActions({ row, path, busy, act, onEdit }: {
  row: { id: string; name: string; status: string; in_use: boolean }; path: string; busy: boolean; act: (f: () => Promise<unknown>) => void; onEdit: () => void;
}) {
  const { t } = useI18n();
  const on = row.status === "active";
  return (
    <div className="actions">
      <IconButton icon="edit" tip={t("edit")} name={row.name} onClick={onEdit} />
      <IconButton icon={on ? "off" : "on"} tip={t(on ? "deactivate" : "activate")} name={row.name} disabled={busy}
        onClick={() => { if (!on || window.confirm(`${row.name}: ${t("deactivate")}?`)) act(() => post(`${path}/${row.id}/status`, { status: on ? "inactive" : "active" })); }} />
      {!row.in_use && <IconButton icon="trash" tip={t("del")} name={row.name} danger disabled={busy}
        onClick={() => { if (window.confirm(`${row.name}: ${t("confirmDelete")}`)) act(() => remove(`${path}/${row.id}`)); }} />}
    </div>
  );
}

function Plans({ rows, load }: { rows: Plan[] | null; load: () => Promise<void> }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const stamps = useStampColumns<Plan>();
  const [form, setForm] = useState<{ id?: string; code: string; name: string; description: string; quota: string } | null>(null);
  const act = (f: () => Promise<unknown>) => run(async () => { try { await f(); } finally { await load(); } });
  const columns: Column<Plan>[] = [
    { label: t("h_code"), sort: "code", render: (p) => <span className="mono">{p.code}</span> },
    { label: t("name"), sort: "name", render: (p) => <span className="stamp"><strong>{p.name}</strong>{p.description && <small>{p.description}</small>}</span> },
    { label: t("quota"), sort: "quota", render: (p) => p.quota ?? t("unlimited") },
    { label: t("h_status"), sort: "status", render: (p) => <Badge kind={p.status}>{t(p.status as "active")}</Badge> },
    ...stamps,
    { label: t("h_actions"), render: (p) => <RowActions row={p} path="/plans" busy={busy} act={act}
      onEdit={() => setForm({ id: p.id, code: p.code, name: p.name, description: p.description ?? "", quota: String(p.quota ?? "") })} /> },
  ];
  if (form) return (
    <form className="card form" onSubmit={(e) => {
      e.preventDefault();
      act(async () => {
        const data = { name: form.name, description: form.description, quota: form.quota ? Number(form.quota) : null };
        if (form.id) await patch(`/plans/${form.id}`, data); else await post("/plans", { ...data, code: form.code });
        setForm(null);
      });
    }}>
      <h2>{form.id ? `${t("edit")}: ${form.code}` : t("newPlan")}</h2>
      <Alert>{code && error(code)}</Alert>
      {!form.id && <Field label={t("orgCode")} maxLength={30} pattern="[A-Za-z0-9\-]+" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />}
      <Field label={t("name")} minLength={2} maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      <Area label={t("descriptionOpt")} maxLength={500} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
      <Field label={t("quotaOpt")} type="number" min={1} required={false} value={form.quota} onChange={(e) => setForm({ ...form, quota: e.target.value })} />
      <FormButtons busy={busy} onClose={() => setForm(null)} />
    </form>
  );
  return <><Alert>{code && error(code)}</Alert><Listing rows={rows} columns={columns} testid="plan" start="active"
    statuses={[["active", t("active")], ["inactive", t("inactive")]]} onAdd={() => setForm({ code: "", name: "", description: "", quota: "" })} /></>;
}

function Promos() {
  const { t, error } = useI18n();
  const { day } = useDates();
  const { busy, code, run } = useAction();
  const levels = useLevels();
  const cycles = useCycles();
  const [rows, setRows] = useState<Promo[] | null>(null);
  const EMPTY = { id: "", code: "", name: "", applies_to: "subscription", kind: "percent", value: "", cycle: "", area: "", level: "", valid_from: today(), valid_to: "" };
  const [form, setForm] = useState<typeof EMPTY | null>(null);
  const load = async () => setRows(await get<Promo[]>("/promos"));
  useEffect(() => { run(load); }, []); // eslint-disable-line
  const act = (f: () => Promise<unknown>) => run(async () => { try { await f(); } finally { await load(); } });
  const worth = (p: Promo) => p.kind === "percent" ? `${p.value}%` : p.kind === "amount" ? money(p.value) : `+${p.value} ${t("monthsUnit")}`;
  const columns: Column<Promo>[] = [
    { label: t("h_code"), sort: "code", render: (p) => <span className="mono">{p.code}</span> },
    { label: t("name"), sort: "name", render: (p) => <span className="stamp"><strong>{p.name}</strong><small>{t(`for_${p.applies_to}`)}</small></span> },
    { label: t("promoValue"), sort: "value", render: worth },
    { label: t("appliesTo"), render: (p) => <span className="stamp">{p.area ?? t("allAreas")}<small>{p.level ?? t("allLevels")}{p.cycle && ` · ${t(p.cycle as "monthly")}`}</small></span> },
    { label: t("validity"), sort: "valid_from", render: (p) => <span className="stamp">{day(p.valid_from)}<small>{t("until")} {day(p.valid_to)}</small></span> },
    { label: t("h_status"), sort: "status", render: (p) => <Badge kind={p.status}>{t(p.status as "active")}</Badge> },
    { label: t("h_actions"), render: (p) => <RowActions row={p} path="/promos" busy={busy} act={act} onEdit={() => setForm({ ...p,
      value: String(p.value), cycle: p.cycle ?? "", area: p.area ?? "", level: p.level ?? "" })} /> },
  ];
  if (form) return (
    <form className="card form" onSubmit={(e) => {
      e.preventDefault();
      act(async () => {
        const data = { name: form.name, value: Number(form.value), cycle: form.cycle, area: form.area, level: form.level, valid_from: form.valid_from, valid_to: form.valid_to,
          applies_to: form.applies_to, kind: form.kind };
        if (form.id) await patch(`/promos/${form.id}`, data); else await post("/promos", { ...data, code: form.code });
        setForm(null);
      });
    }}>
      <h2>{form.id ? `${t("edit")}: ${form.code}` : t("newPromo")}</h2>
      <Alert>{code && error(code)}</Alert>
      {!form.id && <Field label={t("orgCode")} maxLength={30} pattern="[A-Za-z0-9\-]+" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />}
      <Field label={t("name")} minLength={2} maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
      <div className="grid2">
        <Pick label={t("promoFor")} value={form.applies_to} options={[["subscription", t("for_subscription")], ["learning", t("for_learning")]]} onChange={(applies_to) => setForm({ ...form, applies_to })} />
        <Pick label={t("promoKind")} value={form.kind} options={[["percent", t("promo_percent")], ["amount", t("promo_amount")], ["months", t("promo_months")]]} onChange={(kind) => setForm({ ...form, kind })} />
        <Field label={t("promoValue")} type="number" min={1} max={form.kind === "percent" ? 100 : undefined} value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} />
        <Pick label={t("cycle")} empty={t("all")} value={form.cycle} options={cycles} onChange={(cycle) => setForm({ ...form, cycle })} />
        <Field label={t("areaOpt")} placeholder={t("areaHint")} required={false} value={form.area} onChange={(e) => setForm({ ...form, area: e.target.value })} />
        <Pick label={t("p_level")} empty={t("allLevels")} value={form.level} options={levels.filter((l) => l.status === "active").map((l) => [l.code, l.name] as const)} onChange={(level) => setForm({ ...form, level })} />
        <Field label={t("validFrom")} type="date" value={form.valid_from} onChange={(e) => setForm({ ...form, valid_from: e.target.value })} />
        <Field label={t("validTo")} type="date" min={form.valid_from} value={form.valid_to} onChange={(e) => setForm({ ...form, valid_to: e.target.value })} />
      </div>
      <p className="muted">{t("promoHint")}</p>
      <FormButtons busy={busy} onClose={() => setForm(null)} />
    </form>
  );
  return <><Alert>{code && error(code)}</Alert><Listing rows={rows} columns={columns} testid="promo" start="active"
    statuses={[["active", t("active")], ["inactive", t("inactive")]]} onAdd={() => setForm(EMPTY)} /></>;
}

function Bank() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [s, setS] = useState<{ bank_name: string | null; bank_account: string | null; bank_holder: string | null; due_days: number } | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => { run(async () => setS(await get("/billing/settings"))); }, []); // eslint-disable-line
  if (!s) return <Alert>{code && error(code)}</Alert>;
  const set = (v: Partial<typeof s>) => { setS({ ...s, ...v }); setSaved(false); };
  return (
    <form className="card form" onSubmit={(e) => { e.preventDefault(); run(async () => { setS(await patch("/billing/settings", s)); setSaved(true); }); }}>
      <h2>{t("bankTitle")}</h2>
      <Alert>{code && error(code)}</Alert>
      {saved && <p className="ok" role="status">{t("savedNow")}</p>}
      <Field label={t("bankName")} required={false} value={s.bank_name ?? ""} onChange={(e) => set({ bank_name: e.target.value })} />
      <Field label={t("bankAccount")} required={false} inputMode="numeric" value={s.bank_account ?? ""} onChange={(e) => set({ bank_account: e.target.value })} />
      <Field label={t("bankHolder")} required={false} value={s.bank_holder ?? ""} onChange={(e) => set({ bank_holder: e.target.value })} />
      <Field label={t("dueDays")} type="number" min={1} max={60} value={s.due_days || ""} onChange={(e) => set({ due_days: Number(e.target.value) })} />
      <p className="muted">{t("bankHint")}</p>
      <div className="actions"><button className="btn" disabled={busy}>{t("saveChanges")}</button></div>
    </form>
  );
}

export default function PlansPage() {
  const { t } = useI18n();
  const [me] = useMe();
  const [tab, setTab] = useState<"plans" | "rates" | "promos" | "bank">("plans");
  const [plans, setPlans] = useState<Plan[] | null>(null);
  const load = async () => setPlans(await get<Plan[]>("/plans"));
  useEffect(() => { if (me) load().catch(() => {}); }, [me]);
  return (
    <Shell title={t("plans")} sub={t("plansSub")} back={{ href: "/", label: t("back") }}>
      <Tabs value={tab} onChange={setTab} items={[["plans", t("tabPlans")], ["rates", t("tabRates")], ["promos", t("tabPromos")], ["bank", t("tabBank")]]} />
      {me && tab === "plans" && <Plans rows={plans} load={load} />}
      {me && tab === "rates" && <Rates kind="subscription" plans={plans ?? []} />}
      {me && tab === "promos" && <Promos />}
      {me && tab === "bank" && <Bank />}
    </Shell>
  );
}
