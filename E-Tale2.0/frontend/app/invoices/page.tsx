"use client";
import { useState } from "react";
import { get, patch, post, upload } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, Filter, FormButtons, money, Page, ReasonForm, Search, today, useDates, usePaged } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Head = { id: string; code: string; kind: "subscription" | "license" | "student"; name: string; school: string | null; period_start: string; period_end: string;
  issued_on: string; due_on: string; total: number; status: "open" | "paid" | "void"; days_late: number | null; waiting: boolean };
type Invoice = Head & { subtotal: number; discount: number; paid: number; paid_at: string | null; void_reason: string | null;
  bank: { bank_name: string | null; bank_account: string | null; bank_holder: string | null };
  items: { kind: string; label: string; school: string | null; quantity: number; days: number | null; period_days: number | null; unit_price: number; amount: number }[];
  payments: { id: string; code: string; amount: number; paid_on: string; reference: string | null; status: "pending" | "verified" | "rejected"; reject_reason: string | null; has_proof: boolean }[] };
type Run = { preview: boolean; month: string; created: number; total: number; rows: { kind: string; holder: string; problem: string | null; count: number; total: number }[] };

const lastMonth = () => { const d = new Date(`${today().slice(0, 7)}-15T00:00:00Z`); d.setUTCMonth(d.getUTCMonth() - 1); return d.toISOString().slice(0, 7); };

/** Terbitkan tagihan satu bulan: periksa dulu, baru terbitkan. */
function RunForm({ onDone, onClose }: { onDone: () => Promise<void>; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [month, setMonth] = useState(lastMonth());
  const [result, setResult] = useState<Run | null>(null);
  const go = (preview: boolean) => run(async () => { setResult(await post<Run>("/billing/run", { month, preview })); if (!preview) await onDone(); });
  return (
    <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); go(true); }}>
      <h2>{t("issueInvoices")}</h2>
      <Alert>{code && error(code)}</Alert>
      <Field label={t("month")} type="month" value={month} onChange={(e) => { setMonth(e.target.value); setResult(null); }} />
      <p className="muted">{t("issueHint")}</p>
      {result && <>
        <p className="ok" role="status">{result.preview ? t("willIssue") : t("issued")}: {result.created} {t("invoicesUnit")}, {money(result.total)}</p>
        <div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}><table className="data">
          <thead><tr><th>{t("invoiceFor")}</th><th>{t("kind")}</th><th>{t("count")}</th><th>{t("total")}</th><th>{t("h_status")}</th></tr></thead>
          <tbody>{result.rows.map((r, n) => (
            <tr key={n}><td data-label={t("invoiceFor")}>{r.holder}</td><td data-label={t("kind")}>{t(`inv_${r.kind}` as Key)}</td><td data-label={t("count")}>{r.count}</td>
              <td data-label={t("total")} className="num">{money(r.total)}</td><td data-label={t("h_status")}>{r.problem ? t(`pr_${r.problem}` as Key) : t("readyToIssue")}</td></tr>
          ))}</tbody>
        </table></div>
      </>}
      <div className="actions">
        {(!result || !result.preview) && <button className="btn" disabled={busy || !month}>{t("checkFirst")}</button>}
        {result?.preview && result.created > 0 && <button type="button" className="btn" disabled={busy} onClick={() => go(false)}>{t("issueNow")}</button>}
        <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>
      </div>
    </form>
  );
}

function Detail({ row, isSuper, onChange, onClose }: { row: Invoice; isSuper: boolean; onChange: (row: Invoice) => void; onClose: () => void }) {
  const { t, error } = useI18n();
  const { day, month } = useDates();
  const { busy, code, run } = useAction();
  const [mode, setMode] = useState<"" | "pay" | "due" | "void" | { reject: string }>("");
  const left = row.total - row.payments.reduce((s, p) => s + (p.status === "rejected" ? 0 : p.amount), 0);
  const [pay, setPay] = useState({ amount: "", paid_on: today(), reference: "", file: null as File | null });
  const [due, setDue] = useState(row.due_on);
  const label = (i: Invoice["items"][number]) => row.kind === "subscription" && i.kind !== "adjustment" ? t(`role_${i.kind === "admin" ? "school_admin" : i.kind}` as Key)
    : i.kind === "adjustment" ? `${t("adjustment")} ${i.label}` : i.kind === "fee" ? `${t("learningFee")}: ${i.label === "complete" ? t("complete") : t(`sk_${i.label}` as Key)}` : i.kind === "material" ? `${t("creatorMaterial")}: ${i.label}` : i.label;
  const start = row.period_start.slice(0, 7), end = row.period_end.slice(0, 7);
  if (mode === "void" || typeof mode === "object") return <ReasonForm title={mode === "void" ? `${t("voidInvoice")} ${row.code}` : t("rejectPayment")} onClose={() => setMode("")}
    onSend={async (reason) => { onChange(await post<Invoice>(mode === "void" ? `/invoices/${row.id}/void` : `/payments/${mode.reject}/reject`, { reason })); setMode(""); }} />;
  return (
    <div className="card wide">
      <div className="line"><h2>{row.status === "paid" ? t("receipt") : t("invoice")} {row.code}</h2><Badge kind={row.status}>{t(`st_${row.status}`)}</Badge></div>
      <Alert>{code && error(code)}</Alert>
      <dl className="facts">
        <div><dt>{t("invoiceFor")}</dt><dd>{row.name}{row.school && row.school !== row.name && <><br /><small>{row.school}</small></>}</dd></div>
        <div><dt>{t("period")}</dt><dd>{month(row.period_start)}{start !== end && ` – ${month(row.period_end)}`}</dd></div>
        <div><dt>{t("issuedOn")}</dt><dd>{day(row.issued_on)}</dd></div>
        <div><dt>{t("dueOn")}</dt><dd>{day(row.due_on)}{row.days_late !== null && ` (H+${row.days_late})`}</dd></div>
        {row.paid_at && <div><dt>{t("paidAt")}</dt><dd>{day(row.paid_at)}</dd></div>}
        {row.void_reason && <div><dt>{t("reason")}</dt><dd>{row.void_reason}</dd></div>}
      </dl>
      <div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}><table className="data">
        <thead><tr><th>{t("item")}</th><th>{t("quantity")}</th><th>{t("activeDays")}</th><th className="num">{t("unitPrice")}</th><th className="num">{t("amount")}</th></tr></thead>
        <tbody>{row.items.map((i, n) => (
          <tr key={n}>
            <td data-label={t("item")}><span className="stamp">{label(i)}{row.kind === "subscription" && <small>{i.school ?? row.name}</small>}</span></td>
            <td data-label={t("quantity")}>{i.quantity}</td>
            <td data-label={t("activeDays")}>{i.days === null ? "–" : `${i.days} / ${i.quantity * (i.period_days ?? 0)}`}</td>
            <td data-label={t("unitPrice")} className="num">{money(i.unit_price)}</td>
            <td data-label={t("amount")} className="num">{i.amount === 0 && ["student", "parent"].includes(i.kind) ? t("inFee") : money(i.amount)}</td>
          </tr>
        ))}</tbody>
      </table></div>
      <div className="total">
        {row.discount > 0 && <><span>{t("subtotal")}: {money(row.subtotal)}</span><span>{t("discount")}: −{money(row.discount)}</span></>}
        <strong>{t("total")}: {money(row.total)}</strong>
        {row.status === "open" && row.paid > 0 && <span>{t("alreadyPaid")}: {money(row.paid)}</span>}
      </div>
      {row.status === "open" && (row.bank.bank_account
        ? <p className="panel"><span>{t("transferTo")} {row.bank.bank_name} <b className="mono">{row.bank.bank_account}</b> {t("onBehalf")} {row.bank.bank_holder}. {t("writeCode")} <b>{row.code}</b></span></p>
        : <p className="muted">{t("noBankYet")}</p>)}
      {row.payments.length > 0 && <>
        <h3>{t("paymentHistory")}</h3>
        {row.payments.map((p) => (
          <div className="line" key={p.id}>
            <span className="stamp"><b>{money(p.amount)}</b><small>{day(p.paid_on)}{p.reference && ` · ${p.reference}`}{p.reject_reason && ` · ${p.reject_reason}`}</small></span>
            <span className="right"><Badge kind={p.status === "verified" ? "paid" : p.status}>{t(`pay_${p.status}`)}</Badge>
              {isSuper && <span className="actions no-print">
                {p.has_proof && <a className="linkish" href={`/api/payments/${p.id}/proof`} target="_blank" rel="noreferrer">{t("seeProof")}</a>}
                {p.status === "pending" && <><IconButton icon="on" tip={t("verifyPayment")} name={money(p.amount)} disabled={busy} onClick={() => run(async () => onChange(await post<Invoice>(`/payments/${p.id}/verify`)))} />
                  <IconButton icon="cross" tip={t("rejectPayment")} name={money(p.amount)} danger onClick={() => setMode({ reject: p.id })} /></>}
              </span>}</span>
          </div>
        ))}
      </>}
      {mode === "pay" && (
        <form className="panel" onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const done = await post<Invoice & { payment_id: string }>(`/invoices/${row.id}/payments`, { amount: Number(pay.amount), paid_on: pay.paid_on, reference: pay.reference });
            onChange(done); setMode("");
            if (pay.file) onChange(await upload<Invoice>(`/payments/${done.payment_id}/proof`, pay.file));
          });
        }}>
          <div className="grid2">
            <Field label={t("amount")} type="number" min={1} max={left} value={pay.amount} onChange={(e) => setPay({ ...pay, amount: e.target.value })} />
            <Field label={t("transferDate")} type="date" max={today()} value={pay.paid_on} onChange={(e) => setPay({ ...pay, paid_on: e.target.value })} />
            <Field label={t("referenceOpt")} required={false} maxLength={120} value={pay.reference} onChange={(e) => setPay({ ...pay, reference: e.target.value })} />
            <label className="field">{t("proofOpt")}<input type="file" accept="image/png,image/jpeg,image/webp,application/pdf" onChange={(e) => setPay({ ...pay, file: e.target.files?.[0] ?? null })} /></label>
          </div>
          <FormButtons busy={busy} onClose={() => setMode("")} />
        </form>
      )}
      {mode === "due" && (
        <form className="panel" onSubmit={(e) => { e.preventDefault(); run(async () => { onChange(await patch<Invoice>(`/invoices/${row.id}`, { due_on: due })); setMode(""); }); }}>
          <Field label={t("newDue")} type="date" min={row.issued_on} value={due} onChange={(e) => setDue(e.target.value)} />
          <FormButtons busy={busy} onClose={() => setMode("")} />
        </form>
      )}
      <div className="actions no-print">
        {isSuper && row.status === "open" && <>
          <button type="button" className="linkish" onClick={() => { setPay({ ...pay, amount: String(left) }); setMode("pay"); }} disabled={left <= 0}>{t("recordPayment")}</button>
          <button type="button" className="linkish" onClick={() => setMode("due")}>{t("moveDue")}</button>
          {!row.payments.some((p) => p.status !== "rejected") && <button type="button" className="linkish danger" onClick={() => setMode("void")}>{t("voidInvoice")}</button>}
        </>}
        <button type="button" className="linkish" onClick={() => window.print()}>{t("print")}</button>
        <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>
      </div>
    </div>
  );
}

export default function Invoices() {
  const { t, error } = useI18n();
  const { day, month } = useDates();
  const [me] = useMe();
  const { code, run } = useAction();
  const isSuper = !!me?.roles.some((r) => r.role === "super_admin");
  const onlyParent = !!me?.roles.every((r) => r.role === "parent");
  const list = usePaged<Head, Page<Head> & { amount: number }>("/invoices", { key: "period", desc: true }, {}, !!me);
  const [open, setOpen] = useState<Invoice | null>(null);
  const [running, setRunning] = useState(false);
  const columns: Column<Head>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("invoiceFor"), render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{t(`inv_${r.kind}`)}{r.school && r.school !== r.name && ` · ${r.school}`}</small></span> },
    { label: t("period"), sort: "period", render: (r) => month(r.period_start) },
    { label: t("total"), sort: "total", render: (r) => <span className="num">{money(r.total)}</span> },
    { label: t("dueOn"), sort: "due", render: (r) => day(r.due_on) },
    { label: t("h_status"), render: (r) => <span className="stamp"><Badge kind={r.days_late !== null ? "overdue" : r.status}>{r.days_late !== null ? `${t("st_overdue")} (H+${r.days_late})` : t(`st_${r.status}`)}</Badge>{r.waiting && r.status === "open" && <small>{t("pay_pending")}</small>}</span> },
    { label: t("h_actions"), render: (r) => <div className="actions"><IconButton icon="view" tip={t("open")} name={r.code} onClick={() => run(async () => setOpen(await get<Invoice>(`/invoices/${r.id}`)))} /></div> },
  ];
  return (
    <Shell title={t("invoices")} sub={t("invoicesSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{(code || list.code) && error(code || list.code)}</Alert>
      {running ? <RunForm onDone={list.load} onClose={() => setRunning(false)} />
        : open ? <Detail key={open.id} row={open} isSuper={isSuper} onChange={(r) => { setOpen(r); list.load().catch(() => {}); }} onClose={() => setOpen(null)} />
        : (
          <div className="card">
            <div className="toolbar">
              <Search value={list.filters.q ?? ""} onChange={(v) => list.set("q", v)} />
              {!onlyParent && <Filter label={t("kind")} value={list.filters.kind ?? ""} onChange={(v) => list.set("kind", v)} all={t("allKinds")}
                options={[["subscription", t("inv_subscription")], ["license", t("inv_license")], ["student", t("inv_student")]]} />}
              <Filter label={t("h_status")} value={list.filters.status ?? ""} onChange={(v) => list.set("status", v)} all={t("allStatus")}
                options={[["open", t("st_open")], ["overdue", t("st_overdue")], ["paid", t("st_paid")], ["void", t("st_void")]]} />
              {isSuper && <button type="button" className="btn small-btn" onClick={() => setRunning(true)}>{t("issueInvoices")}</button>}
            </div>
            <DataTable columns={columns} testid="invoice" {...list.table} />
            {list.data && !onlyParent && <p className="muted">{t("sumShown")}: <b>{money(list.data.amount)}</b></p>}
          </div>
        )}
    </Shell>
  );
}
