"use client";
import { useEffect, useState } from "react";
import { get, patch, post, remove, upload } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { ProfileForm } from "../../lib/profile";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, StatusFilter, Stamps, useStampColumns } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Role = { role: string; school_id: string | null; limits: string[] | null };
type User = Stamps & { in_use?: boolean; code: string; id: string; name: string; email: string | null; phone: string | null; status: "active" | "inactive"; roles: Role[] };
type Page = { total: number; page: number; size: number; items: User[] };
type Org = { id: string; name: string; status: string };
type Secret = { name: string; login: string | null; temporary_password: string };
type Imported = { created: (Secret & { row: number })[]; errors: { row: number; error: string }[] };

const SCHOOL_ROLES = ["school_admin", "principal", "teacher", "student", "parent"];
const LIMITS = ["school_admin", "teacher", "student", "parent"];

/** Sel CSV yang aman dibuka di Excel (tidak dianggap rumus). */
const cell = (v: string) => `"${(/^[=+\-@\t\r]/.test(v) ? "'" + v : v).replace(/"/g, '""')}"`;

export default function Users() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [data, setData] = useState<Page | null>(null);
  const [schools, setSchools] = useState<Org[]>([]);
  const [foundations, setFoundations] = useState<Org[]>([]);
  const [canCreate, setCanCreate] = useState<string[]>([]);
  const [query, setQuery] = useState({ q: "", role: "", school_id: "", status: "active", sort: "code", desc: false, size: 20, page: 1 });
  const [adding, setAdding] = useState<"" | "add" | "import">("");
  const stampColumns = useStampColumns<User>();
  const [form, setForm] = useState({ name: "", email: "", phone: "", role: "", school_id: "", foundation_id: "", limits: [] as string[] });
  const [secret, setSecret] = useState<Secret | null>(null);
  const [edit, setEdit] = useState<{ id: string; name: string } | null>(null);
  const [children, setChildren] = useState<User[]>([]);
  const [childQ, setChildQ] = useState("");
  const [note, setNote] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [imported, setImported] = useState<Imported | null>(null);

  const isSuper = me?.roles.some((r) => r.role === "super_admin");
  const isFoundation = me?.roles.some((r) => r.role === "foundation");
  const isAdmin = me?.roles.some((r) => r.role === "school_admin");
  const may = me?.permissions.users ?? "";

  const load = async () => {
    const p = new URLSearchParams({ q: query.q, role: query.role, size: String(query.size), page: String(query.page),
      status: query.status, sort: query.sort, desc: String(query.desc) });
    if (query.school_id) p.set("school_id", query.school_id);
    setData(await get<Page>(`/users?${p}`));
  };
  useEffect(() => {
    if (!me) return;
    const timer = setTimeout(() => run(load), 250);
    return () => clearTimeout(timer);
  }, [me, query]); // eslint-disable-line
  useEffect(() => {
    if (!me) return;
    run(async () => {
      if (me.permissions.schools?.includes("R")) setSchools(await get<Org[]>("/schools"));
      if (me.permissions.foundations?.includes("R")) setFoundations(await get<Org[]>("/foundations"));
      setCanCreate((await get<{ create: string[] }>("/users/options")).create);
    });
  }, [me]); // eslint-disable-line

  const schoolName = (id: string | null) => schools.find((s) => s.id === id)?.name;
  const roleText = (u: User) => u.roles.map((r) => [t(`role_${r.role}` as Key), schoolName(r.school_id)].filter(Boolean).join(" – ")).join(", ");
  const act = (action: () => Promise<unknown>) => run(async () => { setNote(""); await action(); await load(); });
  const role = form.role || canCreate[0] || "";
  const openSchools = schools.filter((s) => s.status === "active");
  const openFoundations = foundations.filter((f) => f.status === "active");
  const school = openSchools.find((s) => s.id === (form.school_id || me?.active_school_id))?.id ?? openSchools[0]?.id ?? "";

  const downloadCsv = () => {
    const rows = [["nama", "login", "password_sementara"], ...imported!.created.map((c) => [c.name, c.login ?? "", c.temporary_password])];
    const url = URL.createObjectURL(new Blob(["\ufeff" + rows.map((r) => r.map(cell).join(",")).join("\r\n")], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url; a.download = "password-sementara.csv"; a.click();
    URL.revokeObjectURL(url);
  };

  if (secret) {
    return (
      <Shell title={t("tempTitle")} sub={t("tempHint")}>
        <div className="card center">
          <strong>{secret.name}</strong>
          {secret.login && <p className="muted">{t("login_")}: <span className="mono">{secret.login}</span></p>}
          <div className="secret mono" data-testid="temp">{secret.temporary_password}</div>
          <button className="btn" onClick={() => setSecret(null)}>{t("done")}</button>
        </div>
      </Shell>
    );
  }

  const u = data?.items.find((x) => x.id === edit?.id);
  const columns: Column<User>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("name"), sort: "name", render: (r) => (
      <span className="stamp"><strong>{r.name}</strong>{(r.email || r.phone) && <small>{[r.email, r.phone].filter(Boolean).join(" · ")}</small>}</span>
    ) },
    { label: t("role"), render: (r) => roleText(r) },
    { label: t("h_status"), sort: "status", render: (r) => <span className={`badge ${r.status}`}>{t(r.status)}</span> },
    ...stampColumns,
    ...(may.includes("U") ? [{ label: t("h_actions"), render: (r: User) => r.id !== me?.id && (
      <div className="actions">
        <IconButton icon="edit" tip={t("edit")} name={r.name} onClick={() => {
          setAdding(""); setEdit({ id: r.id, name: isSuper ? "" : r.name }); setChildren([]); setChildQ("");
          window.scrollTo({ top: 0 });
        }} />
        <IconButton icon={r.status === "active" ? "off" : "on"} tip={r.status === "active" ? t("deactivate") : t("activate")} name={r.name}
          disabled={busy} onClick={() => {
            if (r.status === "inactive" || window.confirm(`${r.name}: ${t("deactivate")}?`))
              act(async () => { await patch(`/users/${r.id}`, { status: r.status === "active" ? "inactive" : "active" }); setNote(`${r.code}: ${t("savedNow")}`); });
          }} />
        {r.in_use === false && (
          <IconButton icon="trash" tip={t("del")} name={r.name} danger disabled={busy} onClick={() => {
            if (window.confirm(`${r.name}: ${t("confirmDelete")}`)) run(async () => {
              try { await remove(`/users/${r.id}`); } finally { await load(); }
            });
          }} />
        )}
      </div>
    ) }] : []),
  ];

  return (
    <Shell title={t("users")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {note && <p className="ok" role="status">{note}</p>}
      {u && edit && (
        <div className="card form">
          <h2>{t("edit")}: {u.code}</h2>
          <div className="panel">
                <form onSubmit={(e) => { e.preventDefault(); act(async () => { await patch(`/users/${u.id}`, { name: edit.name }); setEdit(null); setNote(`${u.code}: ${t("savedNow")}`); window.scrollTo({ top: 0 }); }); }}>
                  <Field label={t("name")} minLength={2} maxLength={120} value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} />
                  <button className="linkish">{t("saveChanges")}</button>
                </form>
                <button className="linkish" disabled={busy} onClick={() => run(async () => {
                  const r = await post<Secret>(`/users/${u.id}/temporary-password`);
                  setSecret({ ...r, name: u.name });
                })}>{t("newTemp")}</button>
                {(isSuper || isFoundation) && u.roles.some((r) => r.role === "student") && (
                  <label className="field">{t("move")}
                    <select value="" onChange={(e) => {
                      const school_id = e.target.value;
                      if (school_id && window.confirm(`${u.name} → ${schoolName(school_id)}?`))
                        act(() => post(`/users/${u.id}/transfer`, { school_id }));
                    }}>
                      <option value="">{t("choose")}</option>
                      {openSchools.filter((s) => s.id !== u.roles[0]?.school_id).map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
                    </select>
                  </label>
                )}
                {u.roles.some((r) => r.role === "parent") && !isSuper && (
                  <form onSubmit={(e) => { e.preventDefault(); run(async () => {
                    setChildren((await get<Page>(`/users?role=student&status=active&q=${encodeURIComponent(childQ)}`)).items);
                  }); }}>
                    <Field label={t("childSearch")} value={childQ} onChange={(e) => setChildQ(e.target.value)} />
                    <button className="linkish">{t("linkChild")}</button>
                    {children.map((c) => (
                      <button type="button" className="linkish" key={c.id} onClick={() => run(async () => {
                        await post(`/users/${u.id}/children`, { student_id: c.id });
                        setNote(`${c.name}: ${t("linked")}`); setChildren([]); setEdit(null);
                      })}>+ {c.name}</button>
                    ))}
                  </form>
                )}
                {isAdmin && u.roles.some((r) => r.role === "student") && (
                  <div className="actions">
                    {[true, false].map((granted) => (
                      <button key={String(granted)} className="linkish" onClick={() => run(async () => {
                        await post(`/users/${u.id}/consent`, { granted });
                        setNote(`${t("consent")} – ${u.name}: ${t(granted ? "granted" : "refused")}`);
                      })}>{t(granted ? "recordYes" : "recordNo")}</button>
                    ))}
                  </div>
                )}
              </div>
          {!isSuper && u.roles.some((r) => r.role === "student") && (
            <ProfileForm key={u.id} id={u.id} onSaved={() => { setNote(`${u.name}: ${t("profileSaved")}`); setEdit(null); run(load); window.scrollTo({ top: 0 }); }} />
          )}
          <button type="button" className="linkish" onClick={() => setEdit(null)}>{t("close")}</button>
        </div>
      )}
      {adding === "add" && (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          act(async () => {
            const r = await post<Secret & { name: string }>("/users", {
              name: form.name, email: form.email || null, phone: form.phone || null, role,
              school_id: SCHOOL_ROLES.includes(role) ? school : null,
              foundation_id: role === "foundation" ? form.foundation_id || openFoundations[0]?.id : null,
              limits: role === "school_admin" && form.limits.length ? form.limits : null,
            });
            setSecret({ ...r, name: form.name });
            setForm({ ...form, name: "", email: "", phone: "", limits: [] });
            setAdding("");
          });
        }}>
          <h2>{t("addUser")}</h2>
          <label className="field">{t("role")}
            <select value={role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
              {canCreate.map((r) => <option key={r} value={r}>{t(`role_${r}` as Key)}</option>)}
            </select>
          </label>
          {SCHOOL_ROLES.includes(role) && (
            <label className="field">{t("school")}
              <select value={school} onChange={(e) => setForm({ ...form, school_id: e.target.value })}>
                {openSchools.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </label>
          )}
          {role === "foundation" && (
            <label className="field">{t("foundation")}
              <select value={form.foundation_id || openFoundations[0]?.id} onChange={(e) => setForm({ ...form, foundation_id: e.target.value })}>
                {openFoundations.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
            </label>
          )}
          <Field label={t("name")} minLength={2} maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          <Field label={t("emailOpt")} type="email" required={false} value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          <Field label={t("phone")} inputMode="tel" required={false} value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
          {role === "school_admin" && (
            <fieldset><legend>{t("limits")}</legend>
              {LIMITS.map((r) => (
                <label key={r}><input type="checkbox" checked={form.limits.includes(r)}
                  onChange={(e) => setForm({ ...form, limits: e.target.checked ? [...form.limits, r] : form.limits.filter((x) => x !== r) })} /> {t(`role_${r}` as Key)}</label>
              ))}
              <p className="muted">{t("limitsHint")}</p>
            </fieldset>
          )}
          <button className="btn" disabled={busy}>{t("add")}</button>
          <button type="button" className="linkish" onClick={() => setAdding("")}>{t("close")}</button>
        </form>
      )}

      {adding === "import" && openSchools.length > 0 && (
        <form className="card form" onSubmit={(e) => {
          e.preventDefault();
          if (file) act(async () => setImported(await upload<Imported>(`/users/import?school_id=${school}`, file)));
        }}>
          <h2>{t("import_")}</h2>
          <p className="muted">{t("importHint")} <a href="/api/users/import/template" download>{t("importTemplate")}</a></p>
          <select aria-label={t("school")} value={school} onChange={(e) => setForm({ ...form, school_id: e.target.value })}>
            {openSchools.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
          <input type="file" accept=".xlsx" required aria-label={t("import_")} onChange={(e) => setFile(e.target.files?.[0] ?? null)} />
          <button className="btn outline" disabled={busy}>{t("upload")}</button>
          <button type="button" className="linkish" onClick={() => { setAdding(""); setImported(null); }}>{t("close")}</button>
          {imported && (
            <>
              <p className="ok">{t("created")}: {imported.created.length}</p>
              {imported.created.length > 0 && <button type="button" className="linkish" onClick={downloadCsv}>{t("download")}</button>}
              {imported.errors.length > 0 && <div className="alert">{t("rowErrors")}:
                {imported.errors.map((x) => <div key={x.row}>{t("row")} {x.row}: {error(x.error)}</div>)}</div>}
            </>
          )}
        </form>
      )}
      {!u && !adding && <div className="card">
        <div className="toolbar">
          <input type="search" aria-label={isSuper ? t("findId") : t("find")} placeholder={isSuper ? t("findId") : t("find")} value={query.q}
            onChange={(e) => setQuery({ ...query, q: e.target.value, page: 1 })} />
          <select aria-label={t("role")} value={query.role} onChange={(e) => setQuery({ ...query, role: e.target.value, page: 1 })}>
            <option value="">{t("allRoles")}</option>
            {["super_admin", "foundation", ...SCHOOL_ROLES, "material_creator"].map((r) => <option key={r} value={r}>{t(`role_${r}` as Key)}</option>)}
          </select>
          {schools.length > 1 && (
            <select aria-label={t("school")} value={query.school_id} onChange={(e) => setQuery({ ...query, school_id: e.target.value, page: 1 })}>
              <option value="">{t("school")}: {t("all")}</option>
              {schools.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
            </select>
          )}
          <StatusFilter value={query.status} onChange={(status) => setQuery({ ...query, status, page: 1 })} />
          {canCreate.length > 0 && <button type="button" className="btn small-btn" onClick={() => { setEdit(null); setAdding("add"); }}>{t("addNew")}</button>}
          {canCreate.length > 0 && openSchools.length > 0 && <button type="button" className="btn outline small-btn" onClick={() => { setEdit(null); setAdding("import"); }}>{t("import_")}</button>}
        </div>
        {data && <DataTable columns={columns} rows={data.items} testid="user" sort={{ key: query.sort, desc: query.desc }}
          onSort={(s) => setQuery({ ...query, sort: s.key, desc: s.desc, page: 1 })} page={query.page} size={query.size} total={data.total}
          onPage={(page) => setQuery({ ...query, page })} onSize={(size) => setQuery({ ...query, size, page: 1 })} />}
      </div>}
    </Shell>
  );
}
