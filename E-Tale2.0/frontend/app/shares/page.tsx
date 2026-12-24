"use client";
import { useEffect, useState } from "react";
import { get, post } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Badge, Listing, ReasonForm, useDates } from "../../lib/kit";
import { Material, MaterialView } from "../../lib/material";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps } from "../../lib/table";
import { Alert, Shell, useAction } from "../../lib/ui";

type Share = Stamps & { id: string; material_id: string; code: string; name: string; from_school: string; from_foundation: string | null; to_school: string; to_foundation: string | null;
  status: "pending" | "active" | "rejected" | "ended"; reject_reason: string | null; from_at: string | null; to_at: string | null; can_decide: boolean; can_end: boolean };

export default function Shares() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [rows, setRows] = useState<Share[] | null>(null);
  const [rejecting, setRejecting] = useState<Share | null>(null);
  const [seen, setSeen] = useState<Material | null>(null);
  const load = async () => setRows(await get<Share[]>("/shares"));
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  const act = (r: Share, action: string, ask: string) => { if (window.confirm(`${r.name} → ${r.to_school}\n${ask}`)) run(async () => { try { await post(`/shares/${r.id}/${action}`); } finally { await load(); } }); };
  const side = (r: Share, at: string | null) => <small className={at ? "agreed" : "muted"}>{at ? `✓ ${time(at)}` : r.status === "pending" ? t("waiting") : "–"}</small>;
  const columns: Column<Share>[] = [
    { label: t("title"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.code}</small></span> },
    { label: t("fromSide"), sort: "from_school", render: (r) => <span className="stamp">{r.from_school}<small>{r.from_foundation ?? t("independent")}</small>{side(r, r.from_at)}</span> },
    { label: t("toSchool"), sort: "to_school", render: (r) => <span className="stamp">{r.to_school}<small>{r.to_foundation ?? t("independent")}</small>{side(r, r.to_at)}</span> },
    { label: t("h_status"), sort: "status", render: (r) => <span className="stamp"><Badge kind={r.status}>{t(`sh_${r.status}`)}</Badge>{r.reject_reason && <small>{r.reject_reason}</small>}</span> },
    { label: t("requested"), sort: "created", render: (r) => <span className="stamp">{r.created_by}<small>{time(r.created_at)}</small></span> },
    { label: t("h_actions"), render: (r) => <div className="actions">
      {(r.can_decide || r.status === "active") && <IconButton icon="view" tip={t("open")} name={r.name} onClick={() => run(async () => setSeen(await get<Material>(`/materials/${r.material_id}`)))} />}
      {r.can_decide && <IconButton icon="on" tip={t("approve")} name={r.name} disabled={busy} onClick={() => act(r, "approve", t("askShare"))} />}
      {r.can_decide && <IconButton icon="cross" tip={t("reject")} name={r.name} danger onClick={() => setRejecting(r)} />}
      {r.can_end && !r.can_decide && <IconButton icon="off" tip={t("endShare")} name={r.name} danger disabled={busy} onClick={() => act(r, "end", t("endShare"))} />}
    </div> },
  ];
  return (
    <Shell title={t("shares")} sub={t("sharesSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {seen ? <MaterialView row={seen}><div className="actions"><button type="button" className="linkish" onClick={() => setSeen(null)}>{t("close")}</button></div></MaterialView>
        : rejecting ? <ReasonForm title={`${t("reject")}: ${rejecting.name}`} onClose={() => setRejecting(null)} onSend={async (reason) => { await post(`/shares/${rejecting.id}/reject`, { reason }); setRejecting(null); await load(); }} />
        : <Listing rows={rows} columns={columns} testid="share" statuses={(["pending", "active", "rejected", "ended"] as const).map((s) => [s, t(`sh_${s}`)] as const)} />}
      <p className="muted">{t("shareHow")}</p>
    </Shell>
  );
}
