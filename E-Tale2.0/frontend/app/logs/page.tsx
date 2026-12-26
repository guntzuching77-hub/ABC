"use client";
import { useEffect, useState } from "react";
import { get } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { useMe } from "../../lib/session";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Log = { id: string; time: string; actor: string | null; role: string | null; school: string | null; action: string;
  object: string | null; result: string; detail: unknown };
const ACTIONS = ["login", "logout", "create_user", "update_user", "grant_role", "assign", "unassign", "create_class", "update_class", "delete_foundation", "delete_school", "delete_class", "delete_user",
  "create_school", "update_school", "create_foundation", "update_foundation", "transfer_student", "link_child",
  "set_consent", "import_users", "reset_request", "reset_password", "change_password", "create_student_otp",
  "create_reset_code", "temporary_password", "switch_school", "account_locked",
  "open_material", "complete_material", "save_goals", "reschedule", "start_placement", "submit_placement", "start_practice", "submit_practice", "start_check", "submit_check",
  "create_task", "create_recommendation", "cancel_task", "send_message", "score_answer", "change_mastery", "export_report", "change_notifications",
  "change_config", "approve_config", "set_prerequisites"];

export default function Logs() {
  const { t, error, lang } = useI18n();
  const { code, run } = useAction();
  const [me] = useMe();
  const [data, setData] = useState<{ total: number; items: Log[] } | null>(null);
  const [schools, setSchools] = useState<{ id: string; name: string }[]>([]);
  const [filter, setFilter] = useState({ date_from: "", date_to: "", school_id: "", user: "", role: "", action: "", page: 1, size: 20 });
  const hidden = me?.roles.some((r) => r.role === "super_admin");

  useEffect(() => {
    if (!me) return;
    if (me.permissions.schools?.includes("R")) run(async () => setSchools(await get("/schools")));
  }, [me]); // eslint-disable-line
  useEffect(() => {
    if (!me) return;
    const p = new URLSearchParams(Object.entries(filter).filter(([, v]) => v !== "").map(([k, v]) => [k, String(v)]));
    const timer = setTimeout(() => run(async () => setData(await get(`/logs?${p}`))), 250);
    return () => clearTimeout(timer);
  }, [me, filter]); // eslint-disable-line

  const set = (key: string, value: string) => setFilter({ ...filter, [key]: value, page: 1 });

  return (
    <Shell title={t("logs")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      <div className="card">
        <div className="two">
          <Field label={t("from")} type="date" required={false} value={filter.date_from} onChange={(e) => set("date_from", e.target.value)} />
          <Field label={t("to")} type="date" required={false} value={filter.date_to} onChange={(e) => set("date_to", e.target.value)} />
        </div>
        {schools.length > 1 && (
          <select aria-label={t("school")} value={filter.school_id} onChange={(e) => set("school_id", e.target.value)}>
            <option value="">{t("school")}: {t("all")}</option>
            {schools.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        )}
        {!hidden && <Field label={t("actorName")} required={false} value={filter.user} onChange={(e) => set("user", e.target.value)} />}
        <div className="two">
          <select aria-label={t("role")} value={filter.role} onChange={(e) => set("role", e.target.value)}>
            <option value="">{t("allRoles")}</option>
            {["super_admin", "foundation", "principal", "school_admin", "teacher", "student", "parent", "material_creator"].map((r) =>
              <option key={r} value={r}>{t(`role_${r}` as Key)}</option>)}
          </select>
          <select aria-label={t("activity")} value={filter.action} onChange={(e) => set("action", e.target.value)}>
            <option value="">{t("activity")}: {t("all")}</option>
            {ACTIONS.map((a) => <option key={a}>{a}</option>)}
          </select>
        </div>
      </div>
      <div className="card">
        {data?.items.length === 0 && <p className="muted">{t("empty")}</p>}
        <div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}>
          <table className="data">
            <thead><tr>{[t("h_time"), t("h_user"), t("role"), t("school"), t("activity"), t("h_object"), t("h_result")].map((h) => <th key={h}>{h}</th>)}</tr></thead>
            <tbody>
              {data?.items.map((r) => (
                <tr key={r.id} data-testid="log">
                  <td data-label={t("h_time")}>{new Date(r.time).toLocaleString(lang, { dateStyle: "medium", timeStyle: "medium" })}</td>
                  <td data-label={t("h_user")}>{r.actor ?? "–"}</td>
                  <td data-label={t("role")}>{r.role ?? "–"}</td>
                  <td data-label={t("school")}>{r.school ?? "–"}</td>
                  <td data-label={t("activity")}><span className="stamp">{r.action}{r.detail != null && <small className="mono">{JSON.stringify(r.detail)}</small>}</span></td>
                  <td data-label={t("h_object")}>{r.object && r.object !== r.actor ? r.object : "–"}</td>
                  <td data-label={t("h_result")}><span className={`badge ${r.result === "ok" ? "" : "inactive"}`}>{r.result === "ok" ? t("ok") : r.result}</span></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {data && (
          <div className="pager">
            <span className="muted">{t("total")}: {data.total}</span>
            <select aria-label={t("perPage")} value={filter.size} onChange={(e) => setFilter({ ...filter, size: Number(e.target.value), page: 1 })}>
              {[20, 50, 100].map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
            <span className="pages">
              <button className="linkish" disabled={filter.page <= 1} onClick={() => setFilter({ ...filter, page: filter.page - 1 })}>{t("prev")}</button>
              <span className="muted">{filter.page} / {Math.max(1, Math.ceil(data.total / filter.size))}</span>
              <button className="linkish" disabled={filter.page >= Math.ceil(data.total / filter.size)} onClick={() => setFilter({ ...filter, page: filter.page + 1 })}>{t("next")}</button>
            </span>
          </div>
        )}
      </div>
    </Shell>
  );
}
