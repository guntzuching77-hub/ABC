"use client";
import { useCallback, useEffect, useId, useState } from "react";
import { get } from "./api";
import { Key, useI18n } from "./i18n";
import { Column, DataTable, Sort, useList } from "./table";
import { Field, useAction } from "./ui";

export const SKILLS = ["listening", "speaking", "reading", "writing", "grammar", "vocabulary"] as const;
export type Skill = (typeof SKILLS)[number];

export const money = (n: number) => `Rp${n.toLocaleString("id-ID")}`;
export const today = () => new Date(Date.now() + 7 * 3600_000).toISOString().slice(0, 10); // tanggal WIB

export function useDates() {
  const { lang } = useI18n();
  return {
    day: (d: string | null) => (d ? new Date(`${d.slice(0, 10)}T00:00:00`).toLocaleDateString(lang, { dateStyle: "medium" }) : "–"),
    month: (d: string) => new Date(`${d.slice(0, 10)}T00:00:00`).toLocaleDateString(lang, { month: "long", year: "numeric" }),
    time: (d: string | null) => (d ? new Date(d).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" }) : "–"),
  };
}

export function Pick({ label, value, onChange, options, empty, ...props }: {
  label: string; value: string; onChange: (v: string) => void; options: readonly (readonly [string, string])[]; empty?: string;
} & Omit<React.SelectHTMLAttributes<HTMLSelectElement>, "onChange" | "value">) {
  return (
    <label className="field">{label}
      <select {...props} value={value} onChange={(e) => onChange(e.target.value)}>
        {empty !== undefined && <option value="">{empty}</option>}
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  );
}

export function Area({ label, ...props }: { label: string } & React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  const id = useId();
  return <div className="field"><label htmlFor={id}>{label}</label><textarea id={id} rows={3} {...props} /></div>;
}

/** Saring di baris alat daftar. */
export function Filter({ label, value, onChange, options, all }: {
  label: string; value: string; onChange: (v: string) => void; options: readonly (readonly [string, string])[]; all: string;
}) {
  return (
    <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{all}</option>
      {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
    </select>
  );
}

export function Tabs<T extends string>({ value, onChange, items }: { value: T; onChange: (v: T) => void; items: (readonly [T, string])[] }) {
  return (
    <div className="tabs" role="tablist">
      {items.map(([key, label]) => (
        <button key={key} type="button" role="tab" aria-selected={key === value} onClick={() => onChange(key)}>{label}</button>
      ))}
    </div>
  );
}

export const Badge = ({ kind, children }: { kind: string; children: React.ReactNode }) => <span className={`badge ${kind}`}>{children}</span>;

/** Isian alasan yang wajib, untuk menolak atau membatalkan. */
export function ReasonForm({ title, onSend, onClose }: { title: string; onSend: (reason: string) => Promise<void>; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [reason, setReason] = useState("");
  return (
    <form className="card form" onSubmit={(e) => { e.preventDefault(); run(() => onSend(reason.trim())); }}>
      <h2>{title}</h2>
      {code && <p className="alert" role="alert">{error(code)}</p>}
      <Field label={t("reason")} minLength={3} maxLength={255} value={reason} onChange={(e) => setReason(e.target.value)} />
      <FormButtons busy={busy} label={t("send")} onClose={onClose} />
    </form>
  );
}

export function FormButtons({ busy, label, onClose }: { busy: boolean; label?: string; onClose: () => void }) {
  const { t } = useI18n();
  return (
    <div className="actions">
      <button className="btn" disabled={busy}>{label ?? t("saveChanges")}</button>
      <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>
    </div>
  );
}

type Row = { id: string; code: string; name: string; status?: string; created_at?: string; updated_at?: string };

/** Daftar kecil: cari, saring status, urutkan, dan paging di browser. */
export function Listing<T extends Row>({ rows, columns, testid, statuses, start = "", onAdd, extra }: {
  rows: T[] | null; columns: Column<T>[]; testid: string; statuses?: (readonly [string, string])[]; start?: string;
  onAdd?: () => void; extra?: React.ReactNode;
}) {
  const { t } = useI18n();
  const list = useList<T>(rows ?? [], start);
  return (
    <div className="card">
      <div className="toolbar">
        <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} />
        {statuses && <Filter label={t("h_status")} value={list.status} onChange={list.setStatus} options={statuses} all={t("allStatus")} />}
        {extra}
        {onAdd && <button type="button" className="btn small-btn" onClick={onAdd}>{t("addNew")}</button>}
      </div>
      {rows && <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page}
        size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid={testid} />}
    </div>
  );
}

export type Page<T> = { total: number; page: number; size: number; items: T[] };

/** Daftar besar: paging, urutan, dan saringan dikerjakan server. */
export function usePaged<T extends { id: string }, P extends Page<T> = Page<T>>(path: string, sort: Sort, start: Record<string, string> = {}, ready = true) {
  const [filters, setFilters] = useState<Record<string, string>>(start);
  const [view, setView] = useState({ page: 1, size: 20, sort });
  const [data, setData] = useState<P | null>(null);
  const action = useAction();
  const query = new URLSearchParams({ ...Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== "")),
    page: String(view.page), size: String(view.size), sort: view.sort.key, desc: String(view.sort.desc) }).toString();
  const load = useCallback(async () => setData(await get<P>(`${path}?${query}`)), [path, query]);
  useEffect(() => {
    if (!ready) return;
    const timer = setTimeout(() => action.run(load), 200);
    return () => clearTimeout(timer);
  }, [ready, load]); // eslint-disable-line
  return {
    data, load, code: action.code, filters,
    set: (key: string, value: string) => { setFilters({ ...filters, [key]: value }); setView({ ...view, page: 1 }); },
    table: { rows: data?.items ?? [], total: data?.total ?? 0, page: view.page, size: view.size, sort: view.sort,
      onPage: (page: number) => setView({ ...view, page }), onSize: (size: number) => setView({ ...view, page: 1, size }),
      onSort: (s: Sort) => setView({ ...view, page: 1, sort: s }) },
  };
}

export const Search = ({ value, onChange }: { value: string; onChange: (v: string) => void }) => {
  const { t } = useI18n();
  return <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={value} onChange={(e) => onChange(e.target.value)} />;
};

export function useSkills() {
  const { t } = useI18n();
  return SKILLS.map((s) => [s, t(`sk_${s}`)] as const);
}

export const difficulties = Array.from({ length: 10 }, (_, i) => [String(i + 1), String(i + 1)] as const);

export type Tag = { id: string; code: string; name: string; skill: Skill; subcompetency: string; subcompetency_id: string; usable: boolean; is_draft: boolean };

/** MAT-02: tag kompetensi, subkompetensi, tujuan, dan tingkat kesulitan. */
export function TagFields({ objective, difficulty, onChange }: {
  objective: string; difficulty: number; onChange: (v: { objective_id?: string; difficulty?: number }) => void;
}) {
  const { t } = useI18n();
  const [tags, setTags] = useState<Tag[]>([]);
  const [skill, setSkill] = useState("");
  useEffect(() => { get<Tag[]>("/objectives").then(setTags).catch(() => {}); }, []);
  const chosen = tags.find((x) => x.id === objective);
  const shown = skill || chosen?.skill || "";
  const groups = [...new Set(tags.filter((x) => x.skill === shown).map((x) => x.subcompetency))];
  return (
    <div className="grid2">
      <Pick label={t("skill")} required value={shown} empty={t("choose")} options={useSkills()} onChange={(v) => { setSkill(v); onChange({ objective_id: "" }); }} />
      <Pick label={t("difficulty")} value={String(difficulty)} options={difficulties} onChange={(v) => onChange({ difficulty: Number(v) })} />
      <label className="field wide">{t("objective")}
        <select required value={objective} disabled={!shown} onChange={(e) => onChange({ objective_id: e.target.value })}>
          <option value="">{t("choose")}</option>
          {groups.map((g) => (
            <optgroup key={g} label={g}>
              {tags.filter((x) => x.skill === shown && x.subcompetency === g && (x.usable || x.id === objective)).map((x) => (
                <option key={x.id} value={x.id}>{x.name}{x.is_draft ? ` (${t("draftTag")})` : ""}</option>
              ))}
            </optgroup>
          ))}
        </select>
      </label>
    </div>
  );
}

export type Scores = Partial<Record<Skill, { score: number | null; pending: number }>>;

export function ScoreList({ scores }: { scores: Scores | null }) {
  const { t } = useI18n();
  if (!scores) return <>–</>;
  return (
    <span className="scores">
      {Object.entries(scores).map(([skill, s]) => (
        <span key={skill}>{t(`sk_${skill}` as Key)}: <b>{s!.score ?? "–"}</b>{s!.pending > 0 && <small> ({s!.pending} {t("notGraded")})</small>}</span>
      ))}
    </span>
  );
}
