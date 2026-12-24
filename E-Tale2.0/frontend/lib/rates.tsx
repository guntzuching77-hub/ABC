"use client";
import { useEffect, useState } from "react";
import { get, post, remove } from "./api";
import { Key, useI18n } from "./i18n";
import { Badge, FormButtons, Listing, money, Pick, SKILLS, today, useDates } from "./kit";
import { useLevels } from "./levels";
import { Column, IconButton, Stamps } from "./table";
import { Alert, Field, useAction } from "./ui";

export type Plan = Stamps & { id: string; code: string; name: string; description: string | null; quota: number | null; status: string; in_use: boolean };
type Rate = Stamps & { id: string; plan_id: string | null; item: string | null; cycle: "monthly" | "yearly"; area: string | null; level: string | null;
  min_count: number; price: number; valid_from: string; valid_to: string | null; state: "active" | "future" | "ended" };

export const useCycles = () => { const { t } = useI18n(); return [["monthly", t("monthly")], ["yearly", t("yearly")]] as const; };

/** Tabel harga langganan (per akun) atau biaya belajar (per siswa). Harga lama tidak ditimpa. */
export function Rates({ kind, plans = [] }: { kind: "subscription" | "learning"; plans?: Plan[] }) {
  const { t, error } = useI18n();
  const { day } = useDates();
  const { busy, code, run } = useAction();
  const levels = useLevels();
  const cycles = useCycles();
  const [rows, setRows] = useState<Rate[] | null>(null);
  const EMPTY = { target: "", cycle: "monthly", area: "", level: "", min_count: "1", price: "", valid_from: today() };
  const [form, setForm] = useState<typeof EMPTY | null>(null);
  const load = async () => setRows(await get<Rate[]>(`/rates?kind=${kind}`));
  useEffect(() => { run(load); }, [kind]); // eslint-disable-line
  const learning = kind === "learning";
  const targets: [string, string][] = learning
    ? [["complete", t("complete")], ...SKILLS.map((s) => [s, t(`sk_${s}`)] as [string, string])]
    : plans.filter((p) => p.status === "active").map((p) => [p.id, p.name]);
  const nameOf = (r: Rate) => learning ? (r.item === "complete" ? t("complete") : t(`sk_${r.item}` as Key)) : plans.find((p) => p.id === r.plan_id)?.name ?? "–";
  const act = (action: () => Promise<unknown>) => run(async () => { try { await action(); } finally { await load(); } });
  type Line = Rate & { code: string; name: string; status: string };
  const columns: Column<Line>[] = [
    { label: t(learning ? "feeItem" : "plan"), sort: "name", render: (r) => <strong>{r.name}</strong> },
    { label: t("cycle"), sort: "cycle", render: (r) => t(r.cycle) },
    { label: t("appliesTo"), render: (r) => <span className="stamp">{r.area ?? t("allAreas")}<small>{r.level ?? t("allLevels")}{r.min_count > 1 && ` · ≥ ${r.min_count} ${t(learning ? "studentsUnit" : "accountsUnit")}`}</small></span> },
    { label: t("pricePerMonth"), sort: "price", render: (r) => <span className="num">{money(r.price)}</span> },
    { label: t("validity"), sort: "valid_from", render: (r) => <span className="stamp">{day(r.valid_from)}<small>{t("until")} {r.valid_to ? day(r.valid_to) : t("changedLater")}</small></span> },
    { label: t("h_status"), render: (r) => <Badge kind={r.state}>{t(`rate_${r.state}`)}</Badge> },
    { label: t("h_actions"), render: (r) => (
      <div className="actions">
        {r.state === "active" && !r.valid_to && <IconButton icon="off" tip={t("endToday")} name={r.name} disabled={busy}
          onClick={() => { if (window.confirm(`${r.name}: ${t("endToday")}?`)) act(() => post(`/rates/${r.id}/end`, { valid_to: today() })); }} />}
        {r.state === "future" && <IconButton icon="trash" tip={t("del")} name={r.name} danger disabled={busy}
          onClick={() => { if (window.confirm(`${r.name}: ${t("confirmDelete")}`)) act(() => remove(`/rates/${r.id}`)); }} />}
      </div>
    ) },
  ];
  if (form) return (
    <form className="card form" onSubmit={(e) => {
      e.preventDefault();
      run(async () => {
        await post("/rates", { kind, [learning ? "item" : "plan_id"]: form.target, cycle: form.cycle, area: form.area, level: form.level,
          min_count: Number(form.min_count), price: Number(form.price), valid_from: form.valid_from });
        setForm(null); await load();
      });
    }}>
      <h2>{t("newRate")}</h2>
      <Alert>{code && error(code)}</Alert>
      <Pick label={t(learning ? "feeItem" : "plan")} required empty={t("choose")} value={form.target} options={targets} onChange={(target) => setForm({ ...form, target })} />
      <div className="grid2">
        <Pick label={t("cycle")} value={form.cycle} options={cycles} onChange={(cycle) => setForm({ ...form, cycle })} />
        <Field label={t(learning ? "pricePerStudent" : "pricePerAccount")} type="number" min={0} value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />
        <Field label={t("areaOpt")} placeholder={t("areaHint")} required={false} maxLength={80} value={form.area} onChange={(e) => setForm({ ...form, area: e.target.value })} />
        <Pick label={t("p_level")} empty={t("allLevels")} value={form.level} options={levels.filter((l) => l.status === "active").map((l) => [l.code, l.name] as const)} onChange={(level) => setForm({ ...form, level })} />
        <Field label={t(learning ? "minStudents" : "minAccounts")} type="number" min={1} value={form.min_count} onChange={(e) => setForm({ ...form, min_count: e.target.value })} />
        <Field label={t("validFrom")} type="date" value={form.valid_from} onChange={(e) => setForm({ ...form, valid_from: e.target.value })} />
      </div>
      <p className="muted">{t("rateHint")}</p>
      <FormButtons busy={busy} onClose={() => setForm(null)} />
    </form>
  );
  return (
    <>
      <Alert>{code && error(code)}</Alert>
      <Listing testid="rate" columns={columns} start="active" onAdd={() => setForm(EMPTY)}
        statuses={[["active", t("rate_active")], ["future", t("rate_future")], ["ended", t("rate_ended")]]}
        rows={rows && rows.map((r) => ({ ...r, code: "", name: nameOf(r), status: r.state }))} />
    </>
  );
}
