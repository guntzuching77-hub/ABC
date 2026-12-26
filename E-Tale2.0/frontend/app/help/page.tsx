"use client";
import Link from "next/link";
import { useState } from "react";
import { GUIDES } from "../../lib/guides";
import { Key, useI18n } from "../../lib/i18n";
import { Tabs } from "../../lib/kit";
import { menuFor } from "../../lib/menu";
import { useMe } from "../../lib/session";
import { Shell } from "../../lib/ui";

/** Contoh layar sesuai bahasa dan ukuran layar. */
function Shot({ name, title }: { name: string; title: string }) {
  const { t, lang } = useI18n();
  const file = `/tutorial/${name}.${lang}`;
  return (
    <figure className="shot">
      <a href={`${file}.webp`} target="_blank" rel="noreferrer" title={t("bigger")}>
        <picture>
          <source media="(max-width: 759px)" srcSet={`${file}.hp.webp`} width={390} height={640} />
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`${file}.webp`} alt={`${t("picture")}: ${title}`} width={1200} height={720} loading="lazy" />
        </picture>
      </a>
    </figure>
  );
}

/** Browser belum memuat gambar yang belum terlihat, jadi muat semuanya dulu sebelum mencetak. */
async function printAll() {
  const images = [...document.querySelectorAll<HTMLImageElement>(".shot img")];
  images.forEach((i) => { i.loading = "eager"; });
  await Promise.allSettled(images.map((i) => i.decode()));
  window.print();
}

/** Tutorial untuk role pengguna ini. Super Admin bisa membuka semua, untuk melatih sekolah. */
export default function Help() {
  const { t, lang } = useI18n();
  const [me] = useMe();
  const [chosen, setChosen] = useState("");
  const n = lang === "id" ? 0 : 1;
  const own = [...new Set(me?.roles.map((r) => r.role) ?? [])];
  const all = own.includes("super_admin");
  const roles = all ? ["super_admin", ...Object.keys(GUIDES).filter((r) => r !== "super_admin")] : own;
  const role = chosen || roles[0];
  const guides = GUIDES[role] ?? [];
  const pages = me ? ["/", "/notifications", ...menuFor(me).map((i) => i.href)] : [];
  return (
    <Shell title={t("help")} sub={t("helpSub")} back={{ href: "/", label: t("back") }}>
      {all && <p className="muted noprint">{t("helpAll")}</p>}
      {roles.length > 1 && <Tabs value={role} onChange={setChosen} items={roles.map((r) => [r, t(`role_${r}` as Key)] as const)} />}
      {role && <section className="card wide noprint" aria-label={t("helpContents")}>
        <h2>{t("helpContents")}</h2>
        <ol className="contents">{guides.map((g, i) => <li key={g.title[0]}><a className="chip" href={`#bab-${i + 1}`}>{i + 1}. {g.title[n]}</a></li>)}</ol>
        <p className="muted">{t("sampleNote")}</p>
      </section>}
      {guides.map((g, i) => (
        <section className="card wide guide" id={`bab-${i + 1}`} key={`${role}${g.title[0]}`}>
          <div className="line"><h2>{i + 1}. {g.title[n]}</h2>{role === own[0] && g.page && pages.includes(g.page) && <Link className="noprint" href={g.page}>{t("openPage")}</Link>}</div>
          <ol className="steplist">{g.steps.map((s) => <li key={s[0]}>{s[n]}{s[2] && <Shot name={s[2]} title={g.title[n]} />}</li>)}</ol>
        </section>
      ))}
      {role && <p className="muted noprint">{t("stillStuck")} <Link href="/qna">{t("qna")}</Link>.</p>}
      <button type="button" className="btn small-btn noprint" onClick={printAll}>{t("print")}</button>
    </Shell>
  );
}
