"use client";
import { useState } from "react";
import { post } from "./api";
import { useI18n } from "./i18n";
import { Alert, useAction } from "./ui";

type Room = { id: string; name: string; grade: number | null; level: string; students: { id: string; name: string }[] };

/** ORG-02: tentukan kelas tujuan untuk tiap kelas, hilangkan centang siswa yang tinggal kelas, lalu proses sekaligus. */
export function Promote({ rooms, onDone, onClose }: { rooms: Room[]; onDone: (note: string) => void; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [target, setTarget] = useState<Record<string, string>>({});
  const [stay, setStay] = useState<Set<string>>(new Set());
  const sources = rooms.filter((r) => r.students.length > 0)
    .sort((a, b) => (a.grade ?? 0) - (b.grade ?? 0) || a.name.localeCompare(b.name, undefined, { numeric: true }));
  const moves = sources.filter((r) => target[r.id]).map((r) => ({
    from_id: r.id, to_id: target[r.id] === "leave" ? null : target[r.id],
    student_ids: r.students.filter((s) => !stay.has(s.id)).map((s) => s.id),
  })).filter((m) => m.student_ids.length);
  const total = moves.reduce((n, m) => n + m.student_ids.length, 0);
  const toggle = (id: string) => setStay((old) => { const next = new Set(old); if (!next.delete(id)) next.add(id); return next; });

  return (
    <form className="card form wideform" onSubmit={(e) => {
      e.preventDefault();
      if (window.confirm(`${t("promote")}: ${total} ${t("students").toLowerCase()}. ${t("askPromote")}`)) run(async () => {
        const r = await post<{ moved: number; left: number }>("/classes/promote", { moves });
        onDone(`${r.moved} ${t("promoted")}, ${r.left} ${t("graduated")}.`);
      });
    }}>
      <h2>{t("promote")}</h2>
      <p className="muted">{t("promoteHint")}</p>
      <Alert>{code && error(code)}</Alert>
      {sources.length === 0 && <p className="muted">{t("empty")}</p>}
      {sources.map((r) => (
        <fieldset key={r.id} className="promote">
          <legend>{r.name} <span className="muted">· {r.level}{r.grade ? ` ${r.grade}` : ""} · {r.students.length} {t("students").toLowerCase()}</span></legend>
          <select aria-label={`${t("targetClass")}: ${r.name}`} value={target[r.id] ?? ""} onChange={(e) => setTarget({ ...target, [r.id]: e.target.value })}>
            <option value="">{t("skipClass")}</option>
            {rooms.filter((x) => x.id !== r.id).map((x) => <option key={x.id} value={x.id}>→ {x.name} ({x.level}{x.grade ? ` ${x.grade}` : ""})</option>)}
            <option value="leave">{t("leaveClass")}</option>
          </select>
          {target[r.id] && (
            <div className="checks">
              {r.students.map((s) => (
                <label key={s.id}><input type="checkbox" checked={!stay.has(s.id)} onChange={() => toggle(s.id)} /> {s.name}</label>
              ))}
            </div>
          )}
        </fieldset>
      ))}
      <div className="actions">
        <button className="btn" disabled={busy || !total}>{t("process")} ({total})</button>
        <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>
      </div>
    </form>
  );
}
