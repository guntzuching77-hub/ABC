"use client";
import Link from "next/link";
import { refreshBrand } from "../lib/brand";
import { Dashboard } from "../lib/dashboard";
import { Cards } from "../lib/menu";
import { ProfileCard } from "../lib/profile";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, get, post } from "../lib/api";
import { Key, useI18n } from "../lib/i18n";
import { Me, useMe } from "../lib/session";
import { Alert, Field, Shell, useAction } from "../lib/ui";
import { Children } from "../lib/children";

type Student = { id: string; name: string };

export default function Home() {
  const { t, error } = useI18n();
  const router = useRouter();
  const { busy, code, run } = useAction();
  const [students, setStudents] = useState<Student[]>([]);
  const [q, setQ] = useState("");
  const [otp, setOtp] = useState<{ code: string; student_name: string } | null>(null);
  const [offline, setOffline] = useState(false);
  const [me, setMe] = useMe(() => setOffline(true));
  const isSuper = me?.roles.some((r) => r.role === "super_admin");
  const isTeacher = me?.roles.some((r) => r.role === "teacher");

  const leaveIfLoggedOut = (e: unknown) => {
    if (e instanceof ApiError && e.status === 401) router.replace("/login");
    else setOffline(true);
  };

  useEffect(() => {
    if (!isTeacher) return;
    let stale = false;
    const timer = setTimeout(() => {
      get<Student[]>(`/students?q=${encodeURIComponent(q)}`).then((s) => { if (!stale) setStudents(s); }).catch(leaveIfLoggedOut);
    }, 250);
    return () => { stale = true; clearTimeout(timer); };
  }, [isTeacher, q, me?.active_school_id]); // eslint-disable-line

  if (!me) return <Shell title={offline ? t("e_network") : t("loading")}>{null}</Shell>;

  if (otp) {
    return (
      <Shell title={`${t("codeFor")} ${otp.student_name}`} sub={t("tellStudent")}>
        <div className="card">
          <div className="bigcode" data-testid="otp">{otp.code.slice(0, 3)} {otp.code.slice(3)}</div>
          <p className="muted center">{t("codeValid")}<br />{t("onceOnly")}</p>
          <button className="btn" onClick={() => setOtp(null)}>{t("done")}</button>
        </div>
        <p className="muted">{t("codeNote")}</p>
      </Shell>
    );
  }

  const roleNames = me.roles.map((r) => t(`role_${r.role}` as Key)).join(", ");
  const school = me.schools.find((s) => s.id === me.active_school_id);
  return (
    <Shell title={`${t("hello")}, ${me.name}`} sub={[roleNames, school?.name].filter(Boolean).join(" · ")}
      right={<button className="linkish" disabled={busy} onClick={() => run(async () => {
        try { await post("/auth/logout"); }
        catch (e) { if (!(e instanceof ApiError && e.status === 401)) throw e; }
        router.replace("/login");
      })}>{t("logout")}</button>}>
      <Alert>{code && error(code)}</Alert>
      {me.schools.length > 1 && (
        <label className="field">{t("switchSchool")}
          <select value={me.active_school_id ?? ""} disabled={busy} onChange={(e) => {
            const school_id = e.target.value;
            run(async () => {
              await post("/auth/switch-school", { school_id });
              setStudents([]);
              setMe(await get<Me>("/auth/me"));
              refreshBrand();
            });
          }}>
            {me.schools.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
          </select>
        </label>
      )}
      {(isSuper || me.roles.some((r) => r.role === "foundation")) && <Dashboard all={!!isSuper} />}
      <Cards me={me} />
      {me.roles.some((r) => r.role === "student") && <ProfileCard path="/profile" title={t("myProfile")} />}
      {me.roles.some((r) => r.role === "parent") && <Children />}
      {isTeacher && (
        <div className="card">
          <h2>{t("resetStudent")}</h2>
          <Field label={t("search")} placeholder={t("searchHint")} required={false} value={q} onChange={(e) => setQ(e.target.value)} />
          <div>
            {students.length === 0 && <p className="muted">{t("noStudents")}</p>}
            {students.map((s) => (
              <div className="row" key={s.id}>
                <span className="avatar" aria-hidden="true">{s.name.split(" ").filter((_, i, all) => i === 0 || i === all.length - 1).map((w) => w[0]).join("")}</span>
                <span className="name">{s.name}</span>
                <button className="linkish" disabled={busy} aria-label={`${t("makeCode")}: ${s.name}`}
                  onClick={() => run(async () => setOtp(await post(`/students/${s.id}/reset-otp`)))}>{t("makeCode")}</button>
              </div>
            ))}
          </div>
        </div>
      )}
      <Link className="btn quiet mobile-only" href="/password">{t("changeMine")}</Link>
    </Shell>
  );
}
