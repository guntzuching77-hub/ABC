"use client";
import { useState } from "react";
import { Key, useI18n } from "./i18n";
import { words } from "./words";

export type Stamps = { created_at: string; created_by: string | null; updated_at: string; updated_by: string | null };
export type Sort = { key: string; desc: boolean };
export type Column<T> = { label: string; sort?: string; render: (row: T) => React.ReactNode };

const ICONS = {
  edit: "M4 20h4L19 9a2.800 2.800 0 0 0-4-4L4 16zM13.500 6.500l4 4",
  off: "M12 3v9M6.300 7a8 8 0 1 0 11.400 0",
  on: "M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0zM8 12l3 3 5-6",
  cross: "M6 6l12 12M18 6L6 18",
  gear: "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM12 2v3M12 19v3M4.900 4.900l2.100 2.100M17 17l2.100 2.100M2 12h3M19 12h3M4.900 19.100l2.100-2.100M17 7l2.100-2.100",
  school: "M2 9l10-5 10 5-10 5zM6 12v5c3 3 9 3 12 0v-5M22 9v6",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v6M14 11v6",
  view: "M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z",
  send: "M4 12l16-8-6 16-3-7z",
  star: "M12 3l2.700 5.600 6.300.900-4.500 4.300 1 6.200-5.500-2.900L6.500 20l1-6.200L3 9.500l6.300-.900z",
  share: "M18 8a3 3 0 1 0-3-3M6 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM18 22a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM8.600 10.500l6.500-4M8.600 13.500l6.500 4",
  chart: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  up: "M12 19V5M6 11l6-6 6 6",
  down: "M12 5v14M6 13l6 6 6-6",
  members: "M9 11a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM2 21c0-4 3-6 7-6s7 2 7 6M19 8v6M16 11h6",
};

/** Tombol aksi berupa ikon; keterangannya muncul saat ditunjuk atau difokus. */
export function IconButton({ icon, tip, name, danger, ...props }: {
  icon: keyof typeof ICONS; tip: string; name: string; danger?: boolean;
} & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button type="button" {...props} className={danger ? "iconbtn danger" : "iconbtn"} aria-label={`${tip}: ${name}`} data-tip={tip}>
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
        strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d={ICONS[icon]} /></svg>
    </button>
  );
}

export function Stamp({ at, by }: { at: string; by: string | null }) {
  const { t, lang } = useI18n();
  return (
    <span className="stamp">
      {by ?? t("system")}
      <small>{new Date(at).toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" })}</small>
    </span>
  );
}

/** Kolom "dibuat" dan "diubah" yang sama untuk semua daftar. */
export function useStampColumns<T extends Stamps>(): Column<T>[] {
  const { t } = useI18n();
  return [
    { label: t("h_created"), sort: "created", render: (r) => <Stamp at={r.created_at} by={r.created_by} /> },
    { label: t("h_updated"), sort: "updated", render: (r) => <Stamp at={r.updated_at} by={r.updated_by} /> },
  ];
}

/** Tabel dengan judul kolom yang bisa diklik untuk mengurutkan, plus paging. Di HP menjadi kartu. */
export function DataTable<T extends { id: string }>({ columns, rows, sort, onSort, page, size, total, onPage, onSize, testid }: {
  columns: Column<T>[]; rows: T[]; sort: Sort; onSort: (sort: Sort) => void; page: number; size: number; total: number;
  onPage: (page: number) => void; onSize: (size: number) => void; testid: string;
}) {
  const { t } = useI18n();
  const pages = Math.max(1, Math.ceil(total / size));
  return (
    <>
      <div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}>
        <table className="data">
          <thead>
            <tr>
              {columns.map((c) => (
                <th key={c.label} aria-sort={c.sort === sort.key ? (sort.desc ? "descending" : "ascending") : undefined}>
                  {c.sort ? (
                    <button type="button" onClick={() => onSort({ key: c.sort!, desc: sort.key === c.sort && !sort.desc })}>
                      {c.label} <span aria-hidden="true">{sort.key === c.sort ? (sort.desc ? "▼" : "▲") : "↕"}</span>
                    </button>
                  ) : c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.id} data-testid={testid}>
                {columns.map((c) => <td key={c.label} data-label={c.label}>{c.render(row)}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {rows.length === 0 && <Nothing list={testid} />}
      <div className="pager">
        <span className="muted">{t("total")}: {total}</span>
        <select aria-label={t("perPage")} value={size} onChange={(e) => onSize(Number(e.target.value))}>
          {[20, 50, 100].map((n) => <option key={n}>{n}</option>)}
        </select>
        <span className="pages">
          <button className="linkish" disabled={page <= 1} onClick={() => onPage(page - 1)}>{t("prev")}</button>
          <span className="muted">{page} / {pages}</span>
          <button className="linkish" disabled={page >= pages} onClick={() => onPage(page + 1)}>{t("next")}</button>
        </span>
      </div>
    </>
  );
}

type Listable = Partial<Stamps> & { id: string; code: string; name: string; status?: string };

/** Daftar kosong: katakan apa yang membuatnya terisi. */
export function Nothing({ list }: { list: string }) {
  const { t } = useI18n();
  const hint = `none_${list}`;
  return <p className="muted">{t("empty")} {hint in words && t(hint as Key)}</p>;
}

/** Cari, filter status, urutkan, dan paging di browser untuk daftar kecil (yayasan, sekolah, kelas). */
export function useList<T extends Listable>(rows: T[], startStatus = "active") {
  const [q, setQ] = useState("");
  const [status, setStatus] = useState(startStatus);
  const [sort, setSort] = useState<Sort>({ key: "code", desc: false });
  const [size, setSize] = useState(20);
  const [page, setPage] = useState(1);
  const field = (r: T) => String(sort.key === "created" ? r.created_at : sort.key === "updated" ? r.updated_at
    : (r as unknown as Record<string, unknown>)[sort.key] ?? "");
  const term = q.trim().toLowerCase();
  const found = rows
    .filter((r) => (!status || !r.status || r.status === status) && `${r.code} ${r.name}`.toLowerCase().includes(term))
    .sort((a, b) => field(a).localeCompare(field(b), undefined, { numeric: true }) * (sort.desc ? -1 : 1));
  const current = Math.min(page, Math.max(1, Math.ceil(found.length / size)));
  return {
    q, status, sort, size, page: current, total: found.length, view: found.slice((current - 1) * size, current * size),
    setQ: (v: string) => { setQ(v); setPage(1); }, setStatus: (v: string) => { setStatus(v); setPage(1); },
    setSort, setSize: (n: number) => { setSize(n); setPage(1); }, setPage,
  };
}

export function StatusFilter({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const { t } = useI18n();
  return (
    <select aria-label={t("h_status")} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="active">{t("onlyActive")}</option>
      <option value="inactive">{t("onlyInactive")}</option>
      <option value="">{t("allStatus")}</option>
    </select>
  );
}
