"use client";
import { useEffect, useState } from "react";
import { get, patch, post } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, FormButtons, Listing, money, Pick, today, useDates } from "../../lib/kit";
import { Plan, useCycles } from "../../lib/rates";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Sub = Stamps & { id: string; code: string; name: string; holder: "school" | "foundation"; plan_id: string; plan: string; cycle: "monthly" | "yearly";
  quota: number | null; own_quota: number | null; students_paid_by: "holder" | "parent"; started_on: string; ended_on: string | null; status: string; shared: boolean;
  level: string; days_late: number | null; owed: number | null;
  usage: { total: number; foundation_admins: number; schools: { id: string; name: string; total: number; roles: Record<string, number> }[] } };
type Org = { id: string; name: string; status: string };

export default function Subscriptions() {
  const { t, error } = useI18n();
  const { day } = useDates();
  const { busy, code, run } = useAction();
  const cycles = useCycles();
  const [me] = useMe();
  const [rows, setRows] = useState<Sub[] | null>(null);
  const [orgs, setOrgs] = useState<{ plans: Plan[]; schools: Org[]; foundations: Org[] }>({ plans: [], schools: [], foundations: [] });
  const EMPTY = { id: "", name: "", holder: "foundation", org: "", plan_id: "", cycle: "monthly", quota: "", students_paid_by: "parent", started_on: today() };
  const [form, setForm] = useState<typeof EMPTY | null>(null);
  const [seen, setSeen] = useState<Sub | null>(null);
  const isSuper = me?.roles.some((r) => r.role === "super_admin");
  const load = async () => setRows(await get<Sub[]>("/subscriptions"));
  useEffect(() => {
    if (me) run(async () => {
      await load();
      if (isSuper) {
        const [plans, schools, foundations] = await Promise.all([get<Plan[]>("/plans"), get<Org[]>("/schools"), get<Org[]>("/foundations")]);
        setOrgs({ plans, schools, foundations });
      }
    });
  }, [me]); // eslint-disable-line

  const columns: Column<Sub>[] = [
    { label: t("h_code"), sort: "code", render: (s) => <span className="mono">{s.code}</span> },
    { label: t("holder"), sort: "name", render: (s) => <span className="stamp"><strong>{s.name}</strong><small>{t(s.holder)}</small></span> },
    { label: t("plan"), sort: "plan", render: (s) => <span className="stamp">{s.plan}<small>{t(s.cycle)}</small></span> },
    { label: t("activeAccounts"), render: (s) => <span className="stamp">{s.usage.total}{s.quota !== null && ` / ${s.quota}`}{s.shared && <small>{t("sharedBill")}</small>}</span> },
    { label: t("arrears"), sort: "owed", render: (s) => s.shared ? "–" : <span className="stamp"><b>{money(s.owed ?? 0)}</b>{s.level !== "ok" && <Badge kind={s.level}>{t(`lv_${s.level}` as Key)} (H+{s.days_late})</Badge>}</span> },
    { label: t("h_status"), sort: "status", render: (s) => <span className="stamp"><Badge kind={s.status}>{t(`sub_${s.status}` as Key)}</Badge><small>{day(s.started_on)}{s.ended_on && ` – ${day(s.ended_on)}`}</small></span> },
    { label: t("h_actions"), render: (s) => (
      <div className="actions">
        <IconButton icon="view" tip={t("usage")} name={s.name} onClick={() => setSeen(s)} />
        {isSuper && s.status === "active" && <IconButton icon="edit" tip={t("edit")} name={s.name} onClick={() => setForm({ ...EMPTY, id: s.id, name: s.name, plan_id: s.plan_id,
          cycle: s.cycle, quota: String(s.own_quota ?? ""), students_paid_by: s.students_paid_by })} />}
        {isSuper && s.status === "active" && <IconButton icon="off" tip={t("endSub")} name={s.name} danger disabled={busy} onClick={() => {
          if (window.confirm(`${s.name}: ${t("askEndSub")}`)) run(async () => { await post(`/subscriptions/${s.id}/end`); await load(); });
        }} />}
      </div>
    ) },
  ];
  const active = (list: Org[]) => list.filter((o) => o.status === "active").map((o) => [o.id, o.name] as const);
  return (
    <Shell title={t("subscriptions")} sub={t("subscriptionsSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {form ? (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const data = { plan_id: form.plan_id, cycle: form.cycle, quota: form.quota ? Number(form.quota) : null, students_paid_by: form.students_paid_by };
            if (form.id) await patch(`/subscriptions/${form.id}`, data);
            else await post("/subscriptions", { ...data, started_on: form.started_on, [`${form.holder}_id`]: form.org });
            setForm(null); await load();
          });
        }}>
          <h2>{form.id ? `${t("edit")}: ${form.name}` : t("newSub")}</h2>
          {!form.id && <>
            <Pick label={t("holder")} value={form.holder} options={[["foundation", t("holderFoundation")], ["school", t("holderSchool")]]} onChange={(holder) => setForm({ ...form, holder, org: "" })} />
            <Pick label={t(form.holder as "school")} required empty={t("choose")} value={form.org} options={active(form.holder === "school" ? orgs.schools : orgs.foundations)} onChange={(org) => setForm({ ...form, org })} />
          </>}
          <div className="grid2">
            <Pick label={t("plan")} required empty={t("choose")} value={form.plan_id} options={orgs.plans.filter((p) => p.status === "active" || p.id === form.plan_id).map((p) => [p.id, p.name] as const)} onChange={(plan_id) => setForm({ ...form, plan_id })} />
            <Pick label={t("cycle")} value={form.cycle} options={cycles} onChange={(cycle) => setForm({ ...form, cycle })} />
            <Field label={t("ownQuota")} type="number" min={1} required={false} value={form.quota} onChange={(e) => setForm({ ...form, quota: e.target.value })} />
            {!form.id && <Field label={t("startedOn")} type="date" value={form.started_on} onChange={(e) => setForm({ ...form, started_on: e.target.value })} />}
          </div>
          <Pick label={t("studentsPaidBy")} value={form.students_paid_by} options={[["parent", t("paidByParent")], ["holder", t("paidByHolder")]]} onChange={(students_paid_by) => setForm({ ...form, students_paid_by })} />
          <p className="muted">{t(form.students_paid_by === "parent" ? "paidByParentHint" : "paidByHolderHint")}</p>
          <FormButtons busy={busy} onClose={() => setForm(null)} />
        </form>
      ) : seen ? (
        <div className="card">
          <h2>{t("usage")}: {seen.name}</h2>
          <dl className="facts">
            <div><dt>{t("activeAccounts")}</dt><dd>{seen.usage.total}</dd></div>
            <div><dt>{t("quota")}</dt><dd>{seen.quota ?? t("unlimited")}</dd></div>
            <div><dt>{t("studentsPaidBy")}</dt><dd>{t(seen.students_paid_by === "parent" ? "paidByParent" : "paidByHolder")}</dd></div>
          </dl>
          <div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}><table className="data">
            <thead><tr><th>{t("school")}</th>{["principal", "school_admin", "teacher", "student", "parent"].map((r) => <th key={r}>{t(`role_${r}` as Key)}</th>)}<th>{t("total")}</th></tr></thead>
            <tbody>
              {seen.usage.schools.map((s) => <tr key={s.id}><td data-label={t("school")}>{s.name}</td>
                {["principal", "school_admin", "teacher", "student", "parent"].map((r) => <td key={r} data-label={t(`role_${r}` as Key)}>{s.roles[r] ?? 0}</td>)}
                <td data-label={t("total")}><b>{s.total}</b></td></tr>)}
              {seen.usage.foundation_admins > 0 && <tr><td data-label={t("school")}>{t("foundationAdmins")}</td><td colSpan={5} /><td data-label={t("total")}><b>{seen.usage.foundation_admins}</b></td></tr>}
            </tbody>
          </table></div>
          <div className="actions"><button type="button" className="linkish" onClick={() => setSeen(null)}>{t("close")}</button></div>
        </div>
      ) : <Listing rows={rows} columns={columns} testid="subscription" start="active" statuses={[["active", t("sub_active")], ["ended", t("sub_ended")]]}
        onAdd={isSuper ? () => setForm(EMPTY) : undefined} />}
      <details className="card"><summary>{t("lateRules")}</summary><ul className="history"><li>{t("late_warning")}</li><li>{t("late_read_only")}</li><li>{t("late_hidden")}</li><li>{t("late_blocked")}</li></ul></details>
    </Shell>
  );
}
