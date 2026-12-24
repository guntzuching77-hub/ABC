"use client";
import { useState } from "react";
import { get, post } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, difficulties, Filter, Search, useDates, usePaged, useSkills } from "../../lib/kit";
import { Material, MaterialView } from "../../lib/material";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton } from "../../lib/table";
import { Alert, Shell, useAction } from "../../lib/ui";

type Book = { id: string; code: string; name: string; summary: string | null; source: string; owner_name: string; skill: string; subcompetency: string; difficulty: number;
  published_at: string; stars: number | null; votes: number; my_stars: number | null };
const SOURCES = ["standard", "licensed", "creator", "school", "shared"] as const;

export default function Library() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const skills = useSkills();
  const [me] = useMe();
  const list = usePaged<Book>("/library", { key: "name", desc: false }, {}, !!me);
  const [open, setOpen] = useState<{ book: Book; row: Material } | null>(null);
  const columns: Column<Book>[] = [
    { label: t("title"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.summary ?? r.code}</small></span> },
    { label: t("byName"), render: (r) => <span className="stamp">{r.owner_name}<Badge kind="ready">{t(`src_${r.source}` as Key)}</Badge></span> },
    { label: t("skill"), render: (r) => <span className="stamp">{t(`sk_${r.skill}` as Key)}<small>{r.subcompetency}</small></span> },
    { label: t("difficulty"), render: (r) => r.difficulty },
    { label: t("rating"), sort: "stars", render: (r) => (r.stars ? `★ ${r.stars} (${r.votes})` : "–") },
    { label: t("publishedAt"), sort: "new", render: (r) => time(r.published_at) },
    { label: t("h_actions"), render: (r) => <div className="actions"><IconButton icon="view" tip={t("open")} name={r.name} disabled={busy} onClick={() => run(async () => setOpen({ book: r, row: await get<Material>(`/materials/${r.id}`) }))} /></div> },
  ];
  return (
    <Shell title={t("library")} sub={t("librarySub")} back={{ href: "/", label: t("back") }}>
      <Alert>{(code || list.code) && error(code || list.code)}</Alert>
      {open ? (
        <MaterialView row={open.row}>
          <div className="line"><span>{t("rateIt")}</span>
            <span className="stars" role="group" aria-label={t("rateIt")}>{[1, 2, 3, 4, 5].map((n) => (
              <button key={n} type="button" className={(open.book.my_stars ?? 0) >= n ? "on" : ""} aria-label={`${n} / 5`} aria-pressed={open.book.my_stars === n} disabled={busy}
                onClick={() => run(async () => { const r = await post<Partial<Book>>(`/materials/${open.book.id}/rating`, { stars: n }); setOpen({ ...open, book: { ...open.book, ...r } }); await list.load(); })}>★</button>
            ))}</span></div>
          <div className="actions"><button type="button" className="linkish" onClick={() => setOpen(null)}>{t("close")}</button></div>
        </MaterialView>
      ) : (
        <div className="card">
          <div className="toolbar">
            <Search value={list.filters.q ?? ""} onChange={(v) => list.set("q", v)} />
            <Filter label={t("skill")} value={list.filters.skill ?? ""} onChange={(v) => list.set("skill", v)} options={skills} all={t("allSkills")} />
            <Filter label={t("source")} value={list.filters.source ?? ""} onChange={(v) => list.set("source", v)} options={SOURCES.map((s) => [s, t(`src_${s}`)] as const)} all={t("allSources")} />
            <Filter label={t("difficulty")} value={list.filters.difficulty ?? ""} onChange={(v) => list.set("difficulty", v)} options={difficulties} all={t("allDifficulties")} />
          </div>
          <DataTable columns={columns} testid="book" {...list.table} />
        </div>
      )}
    </Shell>
  );
}
