"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, get, patch, post, remove, upload } from "./api";
import { refreshBrand } from "./brand";
import { useI18n } from "./i18n";
import { SettingsForm } from "./settings";
import { FOUNDATION_PROFILE, FoundationFields, LogoChange, PROFILE, Profile, SchoolFields, foundationImage, logoUrl } from "./school";
import { Column, DataTable, IconButton, StatusFilter, Stamps, useList, useStampColumns } from "./table";
import { Alert, Field, Shell, useAction } from "./ui";

type Org = Stamps & Profile & { school_count?: number; subdomain?: string | null; has_logo?: boolean; has_photo?: boolean; id: string; code: string; name: string; status: "active" | "inactive"; foundation_id?: string | null; in_use?: boolean };
type Me = { permissions: Record<string, string>; roles: { role: string }[] };

/** Layar yayasan dan sekolah. Tombol hanya bantuan tampilan; hak akses ditegakkan di server. */
export function OrgScreen({ kind }: { kind: "schools" | "foundations" }) {
  const { t, error } = useI18n();
  const router = useRouter();
  const { busy, code, run } = useAction();
  const [me, setMe] = useState<Me | null>(null);
  const [rows, setRows] = useState<Org[] | null>(null);
  const [foundations, setFoundations] = useState<Org[]>([]);
  const [editing, setEditing] = useState<Org | null>(null);
  const [name, setName] = useState("");
  const [orgCode, setOrgCode] = useState("");
  const [foundation, setFoundation] = useState("");
  const [assign, setAssign] = useState(""); // yayasan baru saat mengubah sekolah
  const [settings, setSettings] = useState<Org | null>(null);
  const [viewing, setViewing] = useState<{ of: Org; schools: Org[] } | null>(null);
  const [adding, setAdding] = useState(false);
  const [profile, setProfile] = useState<Profile>({});
  const [logo, setLogo] = useState<LogoChange>(null);
  const [photo, setPhoto] = useState<LogoChange>(null);
  const [byFoundation, setByFoundation] = useState("");
  const list = useList<Org>((rows ?? []).filter((r) => !byFoundation || (r.foundation_id ?? "none") === byFoundation));
  const stampColumns = useStampColumns<Org>();

  const load = async () => setRows(await get<Org[]>(`/${kind}`));
  useEffect(() => {
    run(async () => {
      try {
        const who = await get<Me>("/auth/me");
        setMe(who);
        await load();
        if (kind === "schools" && who.permissions.foundations?.includes("R"))
          setFoundations(await get<Org[]>("/foundations"));
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) return router.replace("/login");
        throw e;
      }
    });
  }, [kind]); // eslint-disable-line

  const may = (letter: string) => me?.permissions[kind]?.includes(letter);
  const isSuper = me?.roles.some((r) => r.role === "super_admin");
  const school = kind === "schools";
  const profileOf = (o: Org) => Object.fromEntries((school ? PROFILE : FOUNDATION_PROFILE).map((k) => [k, o[k] ?? ""])) as Profile;
  const open = (o: Org | null) => {
    setAdding(!o); setEditing(o); setProfile(o ? profileOf(o) : {}); setLogo(null); setPhoto(null); setAssign("");
  };
  const saveImages = async (id: string) => {
    for (const [image, change, done] of [["logo", logo, setLogo], ["photo", photo, setPhoto]] as const) {
      const path = `/${kind}/${id}/${image}`;
      if (change instanceof File) await upload(path, change);
      else if (change === "remove") await remove(path);
      done(null);
    }
  };
  const save = (id: string, data: { name?: string; status?: string } & Profile) => run(async () => {
    await patch(`/${kind}/${id}`, data);
    setEditing(null);
    await load();
  });

  const columns: Column<Org>[] = [
    { label: t("h_code"), sort: "code", render: (o) => <span className="mono">{o.code}</span> },
    { label: t("name"), sort: "name", render: (o) => (
      <span className="named">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {o.has_logo && <img className="logo" src={school ? logoUrl(o) : foundationImage(o, "logo")} alt="" />}
        <span>
          <strong>{o.name}</strong>
          {o.city && <small className="muted">{o.city}</small>}
          {o.subdomain && <small className="mono">{o.subdomain}</small>}
          {o.website && <small><a href={o.website} target="_blank" rel="noopener noreferrer">{o.website.replace(/^https?:\/\//i, "")}</a></small>}
        </span>
      </span>
    ) },
    ...(kind === "schools" ? [{ label: t("foundation"), render: (o: Org) => o.foundation_id
      ? foundations.find((f) => f.id === o.foundation_id)?.name : t("independent") }] : []),
    ...(!school ? [{ label: t("f_person"), render: (o: Org) => o.full_name || o.phone || o.email || o.has_photo ? (
      <span className="named">
        {/* eslint-disable-next-line @next/next/no-img-element */}
        {o.has_photo && <img className="logo photo" src={foundationImage(o, "photo")} alt="" />}
        <span>
          {o.full_name}
          {o.phone && <small className="muted">{o.phone}</small>}
          {o.email && <small className="muted">{o.email}</small>}
        </span>
      </span>
    ) : "–" }] : []),
    ...(!school ? [{ label: t("schoolCount"), sort: "school_count", render: (o: Org) => <span>{o.school_count ?? 0}</span> }] : []),
    { label: t("h_status"), sort: "status", render: (o) => <span className={`badge ${o.status}`}>{t(o.status)}</span> },
    ...stampColumns,
    { label: t("h_actions"), render: (o: Org) => (
      <div className="actions">
        {!school && <IconButton icon="school" tip={t("seeSchools")} name={o.name} disabled={busy} onClick={() => run(async () => {
          const all = await get<Org[]>("/schools");
          setViewing({ of: o, schools: all.filter((s) => s.foundation_id === o.id) });
        })} />}
        {may("U") && <IconButton icon="edit" tip={t("edit")} name={o.name}
          onClick={() => open(o)} />}
        {school && <IconButton icon="gear" tip={t("settings")} name={o.name} onClick={() => setSettings(o)} />}
        {isSuper && (
          <IconButton icon={o.status === "active" ? "off" : "on"} tip={o.status === "active" ? t("deactivate") : t("activate")} name={o.name}
            disabled={busy} onClick={() => {
              if (o.status === "inactive") save(o.id, { status: "active" });
              else if (window.confirm(`${o.name}: ${t("confirmOff")}`)) save(o.id, { status: "inactive" });
            }} />
        )}
        {isSuper && o.in_use === false && (
          <IconButton icon="trash" tip={t("del")} name={o.name} danger disabled={busy} onClick={() => {
            if (window.confirm(`${o.name}: ${t("confirmDelete")}`)) run(async () => {
              try { await remove(`/${kind}/${o.id}`); } finally { await load(); }
            });
          }} />
        )}
      </div>
    ) },
  ];
  const activeFoundations = foundations.filter((f) => f.status === "active");
  const current = foundations.find((f) => f.id === editing?.foundation_id);
  const canAssign = school && !!isSuper && current?.status !== "active";

  return (
    <Shell title={t(kind)} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {editing && (
        <form className={school ? "card form wideform" : "card form"} onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            await patch(`/${kind}/${editing.id}`, school
              ? { name: editing.name, ...profile, ...(isSuper ? { subdomain: editing.subdomain || null } : {}), ...(assign ? { foundation_id: assign } : {}) } : { name: editing.name, ...profile });
            await saveImages(editing.id);
            refreshBrand();
            setEditing(null);
            await load();
          });
        }}>
          <h2>{t("edit")}: {editing.code}</h2>
          <Field label={t("name")} minLength={3} maxLength={120} value={editing.name}
            onChange={(e) => setEditing({ ...editing, name: e.target.value })} />
          {canAssign && (
            <>
              <label className="field">{t("foundation")}
                <select value={assign} onChange={(e) => setAssign(e.target.value)}>
                  <option value="">{current ? `${current.name} (${t("inactive")})` : t("independent")}</option>
                  {activeFoundations.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                </select>
              </label>
              <p className="muted">{t("assignHint")}</p>
            </>
          )}
          {school && <SchoolFields value={profile} onChange={setProfile} logo={logo} onLogo={setLogo}
            current={editing.has_logo ? logoUrl(editing) : undefined} subdomain={editing.subdomain ?? ""}
            onSubdomain={isSuper ? (v) => setEditing({ ...editing, subdomain: v }) : undefined} />}
          {!school && <FoundationFields value={profile} onChange={setProfile} logo={logo} onLogo={setLogo} photo={photo} onPhoto={setPhoto}
            currentLogo={editing.has_logo ? foundationImage(editing, "logo") : undefined}
            current={editing.has_photo ? foundationImage(editing, "photo") : undefined} />}
          <div className="actions">
            <button className="btn" disabled={busy}>{t("saveChanges")}</button>
            <button type="button" className="linkish" onClick={() => setEditing(null)}>{t("close")}</button>
          </div>
        </form>
      )}
      {adding && (
        <form className={school ? "card form wideform" : "card form"} onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            const data = { name, code: orgCode };
            const made = await post<Org>(`/${kind}`, school ? { ...data, ...profile, foundation_id: foundation || null } : { ...data, ...profile });
            setName(""); setOrgCode(""); setAdding(false);
            try {
              await saveImages(made.id);
            } catch (failed) {
              setEditing(made); setLogo(null); setPhoto(null); // data sudah tersimpan, hanya gambarnya yang gagal
              throw failed;
            } finally {
              await load();
            }
          });
        }}>
          <h2>{t(kind === "schools" ? "addSchool" : "addFoundation")}</h2>
          <Field label={t("name")} minLength={3} maxLength={120} value={name} onChange={(e) => setName(e.target.value)} />
          <Field label={t("orgCode")} placeholder={t("codeHint")} minLength={2} maxLength={30} pattern="[A-Za-z0-9\-]+"
            value={orgCode} onChange={(e) => setOrgCode(e.target.value)} />
          {kind === "schools" && (
            <label className="field">{t("foundation")}
              <select value={foundation} onChange={(e) => setFoundation(e.target.value)}>
                <option value="">{t("independent")}</option>
                {activeFoundations.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
              </select>
            </label>
          )}
          {school ? <SchoolFields value={profile} onChange={setProfile} logo={logo} onLogo={setLogo} />
            : <FoundationFields value={profile} onChange={setProfile} logo={logo} onLogo={setLogo} photo={photo} onPhoto={setPhoto} />}
          <div className="actions">
            <button className="btn" disabled={busy}>{t("add")}</button>
            <button type="button" className="linkish" onClick={() => setAdding(false)}>{t("close")}</button>
          </div>
        </form>
      )}
      {settings && <SettingsForm school={settings} canEdit={!!may("U")} isSuper={!!isSuper} onClose={() => setSettings(null)} />}
      {viewing && (
        <div className="card">
          <h2>{t("schoolsOf")} {viewing.of.name} ({viewing.schools.length})</h2>
          {viewing.schools.length === 0 ? <p className="muted">{t("noSchoolsYet")}</p> : (
            <div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}>
              <table className="data">
                <thead><tr><th>{t("h_code")}</th><th>{t("name")}</th><th>{t("p_level")}</th><th>{t("p_city")}</th><th>{t("h_status")}</th></tr></thead>
                <tbody>
                  {viewing.schools.map((s) => (
                    <tr key={s.id} data-testid="foundation-school">
                      <td data-label={t("h_code")}><span className="mono">{s.code}</span></td>
                      <td data-label={t("name")}><strong>{s.name}</strong></td>
                      <td data-label={t("p_level")}>{s.level || "–"}</td>
                      <td data-label={t("p_city")}>{s.city || "–"}</td>
                      <td data-label={t("h_status")}><span className={`badge ${s.status}`}>{t(s.status)}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          <div className="actions"><button type="button" className="linkish" onClick={() => setViewing(null)}>{t("close")}</button></div>
        </div>
      )}
      {!editing && !adding && !settings && !viewing && <div className="card">
        <div className="toolbar">
          <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} />
          {kind === "schools" && foundations.length > 0 && (
            <select aria-label={t("foundation")} value={byFoundation} onChange={(e) => { setByFoundation(e.target.value); list.setPage(1); }}>
              <option value="">{t("foundation")}: {t("all")}</option>
              <option value="none">{t("independent")}</option>
              {foundations.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
            </select>
          )}
          <StatusFilter value={list.status} onChange={list.setStatus} />
          {may("C") && <button type="button" className="btn small-btn" onClick={() => open(null)}>{t("addNew")}</button>}
        </div>
        {rows && <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page}
          size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid="org" />}
      </div>}
    </Shell>
  );
}
