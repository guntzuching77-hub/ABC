"use client";
import { useEffect, useState } from "react";
import { get, patch, post, remove, upload } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { LevelGrade, useLevels } from "../../lib/levels";
import { Promote } from "../../lib/promote";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, Stamps, useList, useStampColumns } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Person = { id: string; name: string };
type Imported = { created: number; updated: number; assigned: number; errors: { sheet: string; row: number; error: string }[] };
type Room = Stamps & { in_use?: boolean; code: string; id: string; name: string; grade: number | null; level: string; level_id: string; students: Person[]; teachers: Person[] };

export default function Classes() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [rooms, setRooms] = useState<Room[] | null>(null);
  const [people, setPeople] = useState<{ teacher: Person[]; student: Person[] }>({ teacher: [], student: [] });
  const [name, setName] = useState("");
  const [grade, setGrade] = useState<number | null>(null);
  const [levelId, setLevelId] = useState("");
  const [mode, setMode] = useState<"" | "promote" | "import">("");
  const [file, setFile] = useState<File | null>(null);
  const [imported, setImported] = useState<Imported | null>(null);
  const [note, setNote] = useState("");
  const levels = useLevels(!!me);
  const [open, setOpen] = useState("");
  const [adding, setAdding] = useState(false);
  const [edit, setEdit] = useState<{ id: string; name: string; level_id: string; grade: number | null } | null>(null);
  const [byGrade, setByGrade] = useState("");
  const list = useList<Room>((rooms ?? []).filter((r) => !byGrade || String(r.grade) === byGrade));
  const stampColumns = useStampColumns<Room>();
  const canEdit = me?.permissions.assignment?.includes("U");

  const load = async () => setRooms(await get<Room[]>("/classes"));
  useEffect(() => {
    if (!me) return;
    run(async () => {
      await load();
      if (!me.permissions.assignment?.includes("U")) return;
      const all = async (role: string) => {
        const found: Person[] = [];
        for (let page = 1; page <= 10; page++) {
          const r = await get<{ items: Person[]; total: number }>(`/users?role=${role}&status=active&size=100&page=${page}&school_id=${me.active_school_id}`);
          found.push(...r.items);
          if (found.length >= r.total) break;
        }
        return found;
      };
      setPeople({ teacher: await all("teacher"), student: await all("student") });
    });
  }, [me]); // eslint-disable-line

  const change = (path: string, data: unknown) => run(async () => { await post(path, data); await load(); });

  const room = rooms?.find((r) => r.id === open);
  const columns: Column<Room>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("className"), sort: "name", render: (r) => <strong>{r.name}</strong> },
    { label: t("grade"), sort: "grade", render: (r) => [r.level, r.grade].filter(Boolean).join(" ") },
    { label: t("count_t"), render: (r) => r.teachers.length },
    { label: t("count_s"), render: (r) => r.students.length },
    ...stampColumns,
    { label: t("h_actions"), render: (r) => (
      <div className="actions">
        {canEdit && <IconButton icon="edit" tip={t("edit")} name={r.name} onClick={() => { setEdit({ id: r.id, name: r.name, level_id: r.level_id, grade: r.grade }); window.scrollTo({ top: 0 }); }} />}
        <IconButton icon="members" tip={t("members")} name={r.name} onClick={() => { setOpen(r.id); window.scrollTo({ top: 0 }); }} />
        {me?.permissions.assignment?.includes("C") && r.in_use === false && (
          <IconButton icon="trash" tip={t("del")} name={r.name} danger disabled={busy} onClick={() => {
            if (window.confirm(`${r.name}: ${t("confirmDelete")}`)) run(async () => {
              try { await remove(`/classes/${r.id}`); } finally { await load(); }
            });
          }} />
        )}
      </div>
    ) },
  ];

  return (
    <Shell title={t("classes")} sub={me?.schools.find((s) => s.id === me.active_school_id)?.name} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {room && (
        <section className="card form" aria-label={room.name}>
          <h2>{room.name} <span className="muted">· {room.code} · {room.level} {room.grade}</span></h2>
          {(["teacher", "student"] as const).map((kind) => {
            const members = kind === "teacher" ? room.teachers : room.students;
            return (
              <div key={kind} className="org">
                <strong>{t(kind === "teacher" ? "teachers" : "students")} ({members.length})</strong>
                {members.map((p) => (
                  <div className="line" key={p.id}>
                    <span>{p.name}</span>
                    {canEdit && <button className="linkish" disabled={busy} aria-label={`${t("remove")}: ${p.name}`}
                      onClick={() => change(`/classes/${room.id}/members/end`, { user_id: p.id, kind })}>{t("remove")}</button>}
                  </div>
                ))}
                {canEdit && (
                  <select aria-label={`${t(kind === "teacher" ? "addTeacher" : "addStudent")} ${room.name}`} value="" disabled={busy}
                    onChange={(e) => { if (e.target.value) change(`/classes/${room.id}/members`, { user_id: e.target.value, kind }); }}>
                    <option value="">{t(kind === "teacher" ? "addTeacher" : "addStudent")}…</option>
                    {people[kind].filter((p) => !members.some((m) => m.id === p.id)).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                )}
              </div>
            );
          })}
          <button type="button" className="linkish" onClick={() => setOpen("")}>{t("close")}</button>
        </section>
      )}
      {edit && (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          run(async () => { await patch(`/classes/${edit.id}`, { name: edit.name, level_id: edit.level_id, grade: edit.grade }); setEdit(null); await load(); });
        }}>
          <h2>{t("edit")}: {rooms?.find((r) => r.id === edit.id)?.code}</h2>
          <Field label={t("className")} maxLength={60} value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
          <LevelGrade levels={levels} levelId={edit.level_id} grade={edit.grade} onChange={(level_id, g) => setEdit({ ...edit, level_id, grade: g })} />
          <div className="actions">
            <button className="btn" disabled={busy}>{t("saveChanges")}</button>
            <button type="button" className="linkish" onClick={() => setEdit(null)}>{t("close")}</button>
          </div>
        </form>
      )}
      {adding && (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          run(async () => { await post("/classes", { name, level_id: levelId, grade }); setName(""); setAdding(false); await load(); });
        }}>
          <h2>{t("addClass")}</h2>
          <Field label={t("className")} maxLength={60} value={name} onChange={(e) => setName(e.target.value)} />
          <LevelGrade levels={levels} levelId={levelId} grade={grade} onChange={(id, g) => { setLevelId(id); setGrade(g); }} />
          <div className="actions">
            <button className="btn" disabled={busy}>{t("add")}</button>
            <button type="button" className="linkish" onClick={() => setAdding(false)}>{t("close")}</button>
          </div>
        </form>
      )}
      {note && <p className="ok" role="status">{note}</p>}
      {mode === "promote" && rooms && <Promote rooms={rooms} onClose={() => setMode("")}
        onDone={(text) => { setMode(""); setNote(text); run(load); window.scrollTo({ top: 0 }); }} />}
      {mode === "import" && (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          if (file) run(async () => { setImported(await upload<Imported>("/classes/import", file)); await load(); });
        }}>
          <h2>{t("importExcel")}</h2>
          <p className="muted">{t("importClassHint")}</p>
          <input type="file" required accept=".xlsx" aria-label={t("importExcel")} onChange={(e) => { setFile(e.target.files?.[0] ?? null); setImported(null); }} />
          {imported && (
            <div role="status">
              <p className="ok">{imported.created} {t("created").toLowerCase()}, {imported.updated} {t("updated")}, {imported.assigned} {t("assigned")}.</p>
              {imported.errors.length > 0 && <>
                <p><strong>{t("rowErrors")} ({imported.errors.length})</strong></p>
                <ul className="history">{imported.errors.map((x) => <li key={`${x.sheet}${x.row}`}>{x.sheet}, {t("row").toLowerCase()} {x.row}: {error(x.error)}</li>)}</ul>
              </>}
            </div>
          )}
          <div className="actions">
            <button className="btn" disabled={busy || !file}>{t("upload")}</button>
            <button type="button" className="linkish" onClick={() => setMode("")}>{t("close")}</button>
          </div>
        </form>
      )}
      {!room && !adding && !edit && !mode && <div className="card">
        <div className="toolbar">
          <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} />
          <select aria-label={t("grade")} value={byGrade} onChange={(e) => { setByGrade(e.target.value); list.setPage(1); }}>
            <option value="">{t("grade")}: {t("all")}</option>
            {[...new Set((rooms ?? []).flatMap((r) => r.grade ?? []))].sort((a, b) => a - b).map((g) => <option key={g} value={g}>{t("grade")} {g}</option>)}
          </select>
          {me?.permissions.assignment?.includes("C") && <button type="button" className="btn small-btn" onClick={() => { setNote(""); setAdding(true); }}>{t("addNew")}</button>}
        </div>
        <div className="actions tools">
          {canEdit && <button type="button" className="linkish" onClick={() => { setNote(""); setMode("promote"); }}>{t("promote")}</button>}
          {me?.permissions.assignment?.includes("C") && <button type="button" className="linkish" onClick={() => { setNote(""); setImported(null); setFile(null); setMode("import"); }}>{t("importExcel")}</button>}
          {me && <a className="linkish" href="/api/classes/export" download>{t("exportExcel")}</a>}
        </div>
        {rooms && <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page}
          size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid="class" />}
      </div>}
    </Shell>
  );
}
