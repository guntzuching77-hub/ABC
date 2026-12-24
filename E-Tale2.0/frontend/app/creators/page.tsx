"use client";
import { useEffect, useState } from "react";
import { get, patch, post } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, Listing, Pick, ReasonForm } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps, useStampColumns } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Creator = Stamps & { id: string; code: string; name: string; display_name: string | null; kind: string | null; bank_name: string | null; bank_account: string | null;
  bank_holder: string | null; status: "empty" | "pending" | "approved" | "rejected"; reject_reason: string | null; materials: number; account: string };
const KINDS = ["training_center", "teacher", "writer"] as const;

function MyProfile() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [me, setMe] = useState<Creator | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => { run(async () => setMe(await get<Creator>("/creators/me"))); }, []); // eslint-disable-line
  if (!me) return <Alert>{code && error(code)}</Alert>;
  const set = (v: Partial<Creator>) => { setMe({ ...me, ...v }); setSaved(false); };
  return (
    <form className="card form" onSubmit={(e) => {
      e.preventDefault();
      run(async () => {
        setMe(await patch<Creator>("/creators/me", { display_name: me.display_name, kind: me.kind, bank_name: me.bank_name, bank_account: me.bank_account, bank_holder: me.bank_holder }));
        setSaved(true);
      });
    }}>
      <div className="line"><h2>{t("creatorProfile")}</h2><Badge kind={me.status}>{t(`cr_${me.status}`)}</Badge></div>
      <Alert>{code && error(code)}</Alert>
      {me.reject_reason && <p className="alert">{t("rejectedBecause")}: {me.reject_reason}</p>}
      {saved && <p className="ok" role="status">{t("savedNow")}</p>}
      <Field label={t("displayName")} minLength={2} maxLength={120} value={me.display_name ?? ""} onChange={(e) => set({ display_name: e.target.value })} />
      <Pick label={t("creatorKind")} required empty={t("choose")} value={me.kind ?? ""} options={KINDS.map((k) => [k, t(`ck_${k}`)] as const)} onChange={(kind) => set({ kind })} />
      <Field label={t("bankName")} required={false} value={me.bank_name ?? ""} onChange={(e) => set({ bank_name: e.target.value })} />
      <Field label={t("bankAccount")} required={false} inputMode="numeric" value={me.bank_account ?? ""} onChange={(e) => set({ bank_account: e.target.value })} />
      <Field label={t("bankHolder")} required={false} value={me.bank_holder ?? ""} onChange={(e) => set({ bank_holder: e.target.value })} />
      <p className="muted">{t("creatorHint")}</p>
      <div className="actions"><button className="btn" disabled={busy}>{t("saveChanges")}</button></div>
    </form>
  );
}

function Review() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const stamps = useStampColumns<Creator>();
  const [rows, setRows] = useState<Creator[] | null>(null);
  const [rejecting, setRejecting] = useState<Creator | null>(null);
  const load = async () => setRows(await get<Creator[]>("/creators"));
  useEffect(() => { run(load); }, []); // eslint-disable-line
  const columns: Column<Creator>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("displayName"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong>{r.kind && <small>{t(`ck_${r.kind}` as Key)}</small>}</span> },
    { label: t("bankAccount"), render: (r) => r.bank_account ? <span className="stamp">{r.bank_name} {r.bank_account}<small>{r.bank_holder}</small></span> : "–" },
    { label: t("materials"), sort: "materials", render: (r) => r.materials },
    { label: t("h_status"), sort: "status", render: (r) => <span className="stamp"><Badge kind={r.status}>{t(`cr_${r.status}`)}</Badge>{r.reject_reason && <small>{r.reject_reason}</small>}</span> },
    ...stamps,
    { label: t("h_actions"), render: (r) => <div className="actions">
      {["pending", "rejected"].includes(r.status) && <IconButton icon="on" tip={t("approve")} name={r.name} disabled={busy} onClick={() => run(async () => { try { await post(`/creators/${r.id}/approve`); } finally { await load(); } })} />}
      {["pending", "approved"].includes(r.status) && <IconButton icon="cross" tip={t(r.status === "approved" ? "revoke" : "reject")} name={r.name} danger onClick={() => setRejecting(r)} />}
    </div> },
  ];
  if (rejecting) return <ReasonForm title={`${t("reject")}: ${rejecting.name}`} onClose={() => setRejecting(null)}
    onSend={async (reason) => { await post(`/creators/${rejecting.id}/reject`, { reason }); setRejecting(null); await load(); }} />;
  return <><Alert>{code && error(code)}</Alert><Listing rows={rows} columns={columns} testid="creator"
    statuses={(["pending", "approved", "rejected", "empty"] as const).map((s) => [s, t(`cr_${s}`)] as const)} /><p className="muted">{t("creatorsNote")}</p></>;
}

export default function Creators() {
  const { t } = useI18n();
  const [me] = useMe();
  const isSuper = me?.roles.some((r) => r.role === "super_admin");
  return <Shell title={t("creators")} sub={t("creatorsSub")} back={{ href: "/", label: t("back") }}>{me && (isSuper ? <Review /> : <MyProfile />)}</Shell>;
}
