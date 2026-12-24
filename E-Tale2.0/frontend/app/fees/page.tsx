"use client";
import { useEffect, useState } from "react";
import { get, post, remove } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, FormButtons, Listing, money, Pick, Tabs, today, useDates } from "../../lib/kit";
import { Rates } from "../../lib/rates";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Rule = Stamps & { id: string; kind: "learning" | "material"; system_pct: number; school_pct: number; creator_pct: number; valid_from: string };
type Earning = { id: string; period: string; party: "system" | "school" | "creator"; school: string; creator: string | null; material: string | null; pct: number;
  state: "unpaid" | "ready" | "processing" | "paid"; students: number; base: number; amount: number };
type Payout = Stamps & { id: string; code: string; party: "school" | "creator"; name: string; amount: number; status: "pending" | "paid" | "cancelled"; paid_on: string | null; reference: string | null;
  bank?: { bank_name: string; bank_account: string; bank_holder: string } | null };
type Ready = { party: "school" | "creator"; party_id: string; name: string; amount: number };

function Commissions() {
  const { t, error } = useI18n();
  const { day } = useDates();
  const { busy, code, run } = useAction();
  const [rows, setRows] = useState<Rule[] | null>(null);
  const [form, setForm] = useState<{ kind: "learning" | "material"; system: string; school: string; from: string } | null>(null);
  const load = async () => setRows(await get<Rule[]>("/commissions"));
  useEffect(() => { run(load); }, []); // eslint-disable-line
  type Line = Rule & { code: string; name: string };
  const columns: Column<Line>[] = [
    { label: t("kind"), sort: "name", render: (r) => <strong>{r.name}</strong> },
    { label: t("p_system"), sort: "system_pct", render: (r) => `${r.system_pct}%` },
    { label: t("p_school"), sort: "school_pct", render: (r) => `${r.school_pct}%` },
    { label: t("p_creator"), render: (r) => (r.kind === "material" ? `${r.creator_pct}%` : "–") },
    { label: t("validFrom"), sort: "valid_from", render: (r) => day(r.valid_from) },
    { label: t("h_actions"), render: (r) => <div className="actions">{r.valid_from > today() && <IconButton icon="trash" tip={t("del")} name={r.name} danger disabled={busy}
      onClick={() => { if (window.confirm(t("confirmDelete"))) run(async () => { await remove(`/commissions/${r.id}`); await load(); }); }} />}</div> },
  ];
  const creatorPart = form ? 100 - Number(form.system) - Number(form.school) : 0;
  if (form) return (
    <form className="card form" onSubmit={(e) => {
      e.preventDefault();
      run(async () => { await post("/commissions", { kind: form.kind, system_pct: Number(form.system), school_pct: form.kind === "learning" ? 100 - Number(form.system) : Number(form.school), valid_from: form.from }); setForm(null); await load(); });
    }}>
      <h2>{t("newCommission")}</h2>
      <Alert>{code && error(code)}</Alert>
      <Pick label={t("kind")} value={form.kind} options={[["learning", t("learningFee")], ["material", t("creatorMaterial")]]} onChange={(kind) => setForm({ ...form, kind: kind as "learning" })} />
      <div className="grid2">
        <Field label={`${t("p_system")} (%)`} type="number" min={0} max={100} value={form.system} onChange={(e) => setForm({ ...form, system: e.target.value })} />
        {form.kind === "material" && <Field label={`${t("p_school")} (%)`} type="number" min={0} max={100 - Number(form.system)} value={form.school} onChange={(e) => setForm({ ...form, school: e.target.value })} />}
        <Field label={t("validFrom")} type="date" value={form.from} onChange={(e) => setForm({ ...form, from: e.target.value })} />
      </div>
      <p className="muted">{form.kind === "learning" ? `${t("p_school")}: ${100 - Number(form.system)}%` : `${t("p_creator")}: ${Math.max(creatorPart, 0)}%`}. {t("commissionHint")}</p>
      <FormButtons busy={busy} onClose={() => setForm(null)} />
    </form>
  );
  return <><Alert>{code && error(code)}</Alert><Listing testid="commission" columns={columns} rows={rows && rows.map((r) => ({ ...r, code: "", name: t(r.kind === "learning" ? "learningFee" : "creatorMaterial") }))}
    onAdd={() => setForm({ kind: "learning", system: "", school: "", from: today() })} /></>;
}

function Earnings({ isSuper }: { isSuper: boolean }) {
  const { t, error } = useI18n();
  const { month } = useDates();
  const { code, run } = useAction();
  const [data, setData] = useState<{ rows: Earning[]; totals: Record<Earning["state"], number> } | null>(null);
  useEffect(() => { run(async () => setData(await get("/earnings"))); }, []); // eslint-disable-line
  type Line = Earning & { code: string; name: string; status: string };
  const columns: Column<Line>[] = [
    { label: t("month"), sort: "period", render: (r) => month(r.period) },
    { label: t("source"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.school}</small></span> },
    ...(isSuper ? [{ label: t("party"), sort: "party", render: (r: Line) => <span className="stamp">{t(`p_${r.party}`)}{r.creator && <small>{r.creator}</small>}</span> }] : []),
    { label: t("students"), sort: "students", render: (r) => r.students },
    { label: t("base"), sort: "base", render: (r) => <span className="num">{money(r.base)}</span> },
    { label: t("share"), sort: "amount", render: (r) => <span className="stamp num"><b>{money(r.amount)}</b><small>{r.pct}%</small></span> },
    { label: t("h_status"), sort: "state", render: (r) => <Badge kind={r.state}>{t(`ea_${r.state}`)}</Badge> },
  ];
  return (
    <>
      <Alert>{code && error(code)}</Alert>
      {data && <dl className="stats">{(["unpaid", "ready", "processing", "paid"] as const).map((s) => <div className="stat" key={s}><dt>{t(`ea_${s}`)}</dt><dd className="price">{money(data.totals[s])}</dd></div>)}</dl>}
      <Listing testid="earning" columns={columns} rows={data && data.rows.map((r) => ({ ...r, code: "", name: r.material ?? t("learningFee"), status: r.state }))}
        statuses={(["unpaid", "ready", "processing", "paid"] as const).map((s) => [s, t(`ea_${s}`)] as const)} />
      <p className="muted">{t("earningHint")}</p>
    </>
  );
}

function Payouts({ isSuper }: { isSuper: boolean }) {
  const { t, error } = useI18n();
  const { day } = useDates();
  const { busy, code, run } = useAction();
  const [rows, setRows] = useState<Payout[] | null>(null);
  const [ready, setReady] = useState<Ready[]>([]);
  const [paying, setPaying] = useState<{ row: Payout; paid_on: string; reference: string } | null>(null);
  const load = async () => { setRows(await get<Payout[]>("/payouts")); if (isSuper) setReady(await get<Ready[]>("/payouts/ready")); };
  useEffect(() => { run(load); }, []); // eslint-disable-line
  const act = (f: () => Promise<unknown>) => run(async () => { try { await f(); } finally { await load(); } });
  const columns: Column<Payout>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("receiver"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{t(`p_${r.party}`)}{r.bank && ` · ${r.bank.bank_name ?? ""} ${r.bank.bank_account ?? ""} (${r.bank.bank_holder ?? ""})`}</small></span> },
    { label: t("amount"), sort: "amount", render: (r) => <span className="num">{money(r.amount)}</span> },
    { label: t("h_status"), sort: "status", render: (r) => <span className="stamp"><Badge kind={r.status}>{t(`po_${r.status}`)}</Badge>{r.paid_on && <small>{day(r.paid_on)} · {r.reference}</small>}</span> },
    ...(isSuper ? [{ label: t("h_actions"), render: (r: Payout) => <div className="actions">{r.status === "pending" && <>
      <IconButton icon="on" tip={t("markPaid")} name={r.name} onClick={() => setPaying({ row: r, paid_on: today(), reference: "" })} />
      <IconButton icon="cross" tip={t("cancelTransfer")} name={r.name} danger disabled={busy} onClick={() => { if (window.confirm(`${r.name}: ${t("cancelTransfer")}?`)) act(() => post(`/payouts/${r.id}/cancel`)); }} /></>}</div> }] : []),
  ];
  if (paying) return (
    <form className="card form" onSubmit={(e) => { e.preventDefault(); act(async () => { await post(`/payouts/${paying.row.id}/paid`, { paid_on: paying.paid_on, reference: paying.reference }); setPaying(null); }); }}>
      <h2>{t("markPaid")}: {paying.row.name}, {money(paying.row.amount)}</h2>
      <Alert>{code && error(code)}</Alert>
      <Field label={t("transferDate")} type="date" max={today()} value={paying.paid_on} onChange={(e) => setPaying({ ...paying, paid_on: e.target.value })} />
      <Field label={t("reference")} minLength={2} maxLength={120} value={paying.reference} onChange={(e) => setPaying({ ...paying, reference: e.target.value })} />
      <FormButtons busy={busy} onClose={() => setPaying(null)} />
    </form>
  );
  return (
    <>
      <Alert>{code && error(code)}</Alert>
      {ready.length > 0 && <div className="card"><h2>{t("readyToPay")}</h2>{ready.map((r) => (
        <div className="line" key={r.party_id}><span className="stamp"><b>{r.name}</b><small>{t(`p_${r.party}` as Key)}</small></span>
          <span className="right"><b>{money(r.amount)}</b><button type="button" className="chip" disabled={busy} onClick={() => act(() => post("/payouts", { party: r.party, party_id: r.party_id }))}>{t("makePayout")}</button></span></div>
      ))}</div>}
      <Listing testid="payout" columns={columns} rows={rows} statuses={(["pending", "paid", "cancelled"] as const).map((s) => [s, t(`po_${s}`)] as const)} />
    </>
  );
}

export default function Fees() {
  const { t } = useI18n();
  const [me] = useMe();
  const isSuper = !!me?.roles.some((r) => r.role === "super_admin");
  const [tab, setTab] = useState<"earnings" | "payouts" | "rates" | "commissions">("earnings");
  return (
    <Shell title={t("fees")} sub={t("feesSub")} back={{ href: "/", label: t("back") }}>
      <Tabs value={tab} onChange={setTab} items={[["earnings", t("tabEarnings")], ["payouts", t("tabPayouts")],
        ...(isSuper ? [["rates", t("tabFees")], ["commissions", t("tabCommission")]] as const : [])]} />
      {me && tab === "earnings" && <Earnings isSuper={isSuper} />}
      {me && tab === "payouts" && <Payouts isSuper={isSuper} />}
      {isSuper && tab === "rates" && <Rates kind="learning" />}
      {isSuper && tab === "commissions" && <Commissions />}
    </Shell>
  );
}
