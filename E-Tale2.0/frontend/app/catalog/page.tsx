"use client";
import { useEffect, useState } from "react";
import { get, patch, post, remove } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Area, Badge, FormButtons, Listing, money, Page, Pick, ReasonForm, Tabs, today, useDates } from "../../lib/kit";
import { useLevels } from "../../lib/levels";
import type { MaterialRow } from "../../lib/material";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Product = Stamps & { id: string; code: string; name: string; description: string | null; model: "monthly" | "package" | "level" | "school"; level_id: string | null; level: string | null;
  price: number; per_user: boolean; is_promoted: boolean; status: string; materials: { id: string; code: string; name: string }[]; license?: string; in_use?: boolean; schools?: number };
type Item = { id: string; code: string; name: string; summary: string | null; price: number; creator: string; skill: string; subcompetency: string; difficulty: number; is_promoted: boolean; license?: string; stars: number | null; votes: number };
type License = Stamps & { id: string; code: string; school: string; kind: "product" | "material"; name: string; model: string; per_user: boolean; creator: string | null; price: number; status: string; note: string | null;
  reject_reason: string | null; started_on: string | null; ended_on: string | null; contract_until: string | null; classes: string[]; can_decide: boolean; can_end: boolean };
type Asking = { product_id?: string; material_id?: string; name: string; price: number };

function RequestForm({ item, onDone, onClose }: { item: Asking; onDone: () => void; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [classes, setClasses] = useState<{ id: string; name: string }[]>([]);
  const [form, setForm] = useState({ until: "", note: "", class_ids: [] as string[] });
  useEffect(() => { if (item.material_id) get<{ id: string; name: string }[]>("/classes").then(setClasses).catch(() => {}); }, []); // eslint-disable-line
  return (
    <form className="card form" onSubmit={(e) => {
      e.preventDefault();
      run(async () => { await post("/licenses", { product_id: item.product_id, material_id: item.material_id, class_ids: form.class_ids, contract_until: form.until || null, note: form.note }); onDone(); });
    }}>
      <h2>{t("requestLicense")}: {item.name}</h2>
      <Alert>{code && error(code)}</Alert>
      {item.material_id && <fieldset><legend>{t("onlyClasses")}</legend>{classes.map((c) => (
        <label className="plain" key={c.id}><input type="checkbox" checked={form.class_ids.includes(c.id)} onChange={(e) => setForm({ ...form, class_ids: e.target.checked ? [...form.class_ids, c.id] : form.class_ids.filter((x) => x !== c.id) })} />{c.name}</label>
      ))}</fieldset>}
      <Field label={t("contractOpt")} type="date" min={today()} required={false} value={form.until} onChange={(e) => setForm({ ...form, until: e.target.value })} />
      <Field label={t("note")} required={false} maxLength={255} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
      <p className="muted">{t(item.material_id ? "creatorBillHint" : "productBillHint")}</p>
      <FormButtons busy={busy} label={t("send")} onClose={onClose} />
    </form>
  );
}

function Shop() {
  const { t, error } = useI18n();
  const { code, run } = useAction();
  const [data, setData] = useState<{ can_request: boolean; products: Product[]; materials: Item[] } | null>(null);
  const [asking, setAsking] = useState<Asking | null>(null);
  const [q, setQ] = useState("");
  const load = async () => setData(await get("/catalog"));
  useEffect(() => { run(load); }, []); // eslint-disable-line
  if (asking) return <RequestForm item={asking} onClose={() => setAsking(null)} onDone={() => { setAsking(null); run(load); }} />;
  const match = (x: { name: string; code: string }) => `${x.name} ${x.code}`.toLowerCase().includes(q.trim().toLowerCase());
  const button = (license: string | undefined, ask: Asking) => license ? <Badge kind={license}>{t(`li_${license}` as Key)}</Badge>
    : data?.can_request && <button type="button" className="btn small-btn" onClick={() => setAsking(ask)}>{t("requestLicense")}</button>;
  return (
    <>
      <Alert>{code && error(code)}</Alert>
      <div className="toolbar"><input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={q} onChange={(e) => setQ(e.target.value)} /></div>
      {data && <>
        <h2>{t("platformProducts")}</h2>
        {data.products.length === 0 && <p className="muted">{t("empty")}</p>}
        <div className="shop">{data.products.filter(match).map((p) => (
          <div className="card" key={p.id} data-testid="product-card">
            {p.is_promoted && <span><Badge kind="promo">{t("promoted_")}</Badge></span>}
            <h2>{p.name}</h2>
            <span className="muted">{t(`md_${p.model}`)}{p.level && ` ${p.level}`}</span>
            {p.description && <p className="muted">{p.description}</p>}
            <details><summary>{p.materials.length} {t("materialsUnit")}</summary><ul className="history">{p.materials.map((m) => <li key={m.id}>{m.name}</li>)}</ul></details>
            <span className="price">{money(p.price)}</span><small className="muted">{t(p.per_user ? "perStudentMonth" : "perSchoolMonth")}</small>
            {button(p.license, { product_id: p.id, name: p.name, price: p.price })}
          </div>
        ))}</div>
        <h2>{t("creatorMaterials")}</h2>
        {data.materials.length === 0 && <p className="muted">{t("empty")}</p>}
        <div className="shop">{data.materials.filter(match).map((m) => (
          <div className="card" key={m.id} data-testid="creator-card">
            {m.is_promoted && <span><Badge kind="promo">{t("promoted_")}</Badge></span>}
            <h2>{m.name}</h2>
            <span className="muted">{t("byName")} {m.creator}{m.stars && ` · ★ ${m.stars} (${m.votes})`}</span>
            <span className="muted">{t(`sk_${m.skill}` as Key)} · {m.subcompetency} · {t("difficulty")} {m.difficulty}</span>
            {m.summary && <p className="muted">{m.summary}</p>}
            <span className="price">{money(m.price)}</span><small className="muted">{t("perStudentMonth")}</small>
            {button(m.license, { material_id: m.id, name: m.name, price: m.price })}
          </div>
        ))}</div>
      </>}
    </>
  );
}

function Licenses() {
  const { t, error } = useI18n();
  const { day } = useDates();
  const { busy, code, run } = useAction();
  const [rows, setRows] = useState<License[] | null>(null);
  const [rejecting, setRejecting] = useState<License | null>(null);
  const load = async () => setRows(await get<License[]>("/licenses"));
  useEffect(() => { run(load); }, []); // eslint-disable-line
  const act = (r: License, action: string, ask: Key) => { if (window.confirm(`${r.name}, ${money(r.price)}\n${t(ask)}`)) run(async () => { try { await post(`/licenses/${r.id}/${action}`); } finally { await load(); } }); };
  const columns: Column<License>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("item"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.creator ? `${t("byName")} ${r.creator}` : t(`md_${r.model}` as Key)}</small>{r.classes.length > 0 && <small>{r.classes.join(", ")}</small>}</span> },
    { label: t("school"), sort: "school", render: (r) => r.school },
    { label: t("price"), sort: "price", render: (r) => <span className="stamp num">{money(r.price)}<small>{t(r.per_user ? "perStudentMonth" : "perSchoolMonth")}</small></span> },
    { label: t("validity"), sort: "started_on", render: (r) => <span className="stamp">{day(r.started_on)}<small>{t("until")} {r.ended_on || r.contract_until ? day(r.ended_on ?? r.contract_until) : t("stopped_")}</small></span> },
    { label: t("h_status"), sort: "status", render: (r) => <span className="stamp"><Badge kind={r.status}>{t(`li_${r.status}` as Key)}</Badge>{r.reject_reason && <small>{r.reject_reason}</small>}{r.note && <small>{r.note}</small>}</span> },
    { label: t("h_actions"), render: (r) => <div className="actions">
      {r.can_decide && <IconButton icon="on" tip={t("approve")} name={r.name} disabled={busy} onClick={() => act(r, "approve", "askLicense")} />}
      {r.can_decide && <IconButton icon="cross" tip={t("reject")} name={r.name} danger onClick={() => setRejecting(r)} />}
      {r.can_end && <IconButton icon="off" tip={t("endLicense")} name={r.name} danger disabled={busy} onClick={() => act(r, "end", "askEndLicense")} />}
    </div> },
  ];
  if (rejecting) return <ReasonForm title={`${t("reject")}: ${rejecting.name}`} onClose={() => setRejecting(null)} onSend={async (reason) => { await post(`/licenses/${rejecting.id}/reject`, { reason }); setRejecting(null); await load(); }} />;
  return <><Alert>{code && error(code)}</Alert><Listing rows={rows} columns={columns} testid="license"
    statuses={(["pending", "active", "stopped", "expired", "rejected", "ended"] as const).map((s) => [s, t(`li_${s}`)] as const)} /></>;
}

function Products() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const levels = useLevels();
  const [rows, setRows] = useState<Product[] | null>(null);
  const [books, setBooks] = useState<MaterialRow[]>([]);
  const EMPTY = { id: "", code: "", name: "", description: "", model: "monthly", level_id: "", price: "", per_user: false, is_promoted: false, material_ids: [] as string[] };
  const [form, setForm] = useState<typeof EMPTY | null>(null);
  const load = async () => setRows(await get<Product[]>("/products"));
  useEffect(() => {
    run(async () => {
      await load();
      const all: MaterialRow[] = [];
      for (let page = 1; ; page++) {
        const part = await get<Page<MaterialRow>>(`/materials?owner=platform&size=100&page=${page}`);
        all.push(...part.items);
        if (all.length >= part.total || !part.items.length) break;
      }
      setBooks(all.filter((b) => b.has_live && !b.is_standard));
    });
  }, []); // eslint-disable-line
  const act = (f: () => Promise<unknown>) => run(async () => { try { await f(); } finally { await load(); } });
  const columns: Column<Product>[] = [
    { label: t("h_code"), sort: "code", render: (p) => <span className="mono">{p.code}</span> },
    { label: t("name"), sort: "name", render: (p) => <span className="stamp"><strong>{p.name}</strong><small>{t(`md_${p.model}`)}{p.level && ` ${p.level}`}</small></span> },
    { label: t("price"), sort: "price", render: (p) => <span className="stamp num">{money(p.price)}<small>{t(p.per_user ? "perStudentMonth" : "perSchoolMonth")}</small></span> },
    { label: t("materials"), render: (p) => p.materials.length },
    { label: t("schoolsUsing"), sort: "schools", render: (p) => p.schools },
    { label: t("h_status"), sort: "status", render: (p) => <span className="stamp"><Badge kind={p.status}>{t(p.status as "active")}</Badge>{p.is_promoted && <small>{t("promoted_")}</small>}</span> },
    { label: t("h_actions"), render: (p) => <div className="actions">
      <IconButton icon="edit" tip={t("edit")} name={p.name} onClick={() => setForm({ ...EMPTY, id: p.id, code: p.code, name: p.name, description: p.description ?? "", model: p.model, level_id: p.level_id ?? "", price: String(p.price), per_user: p.per_user, is_promoted: p.is_promoted, material_ids: p.materials.map((m) => m.id) })} />
      <IconButton icon={p.status === "active" ? "off" : "on"} tip={t(p.status === "active" ? "deactivate" : "activate")} name={p.name} disabled={busy} onClick={() => act(() => post(`/products/${p.id}/status`, { status: p.status === "active" ? "inactive" : "active" }))} />
      {!p.in_use && <IconButton icon="trash" tip={t("del")} name={p.name} danger disabled={busy} onClick={() => { if (window.confirm(`${p.name}: ${t("confirmDelete")}`)) act(() => remove(`/products/${p.id}`)); }} />}
    </div> },
  ];
  if (form) return (
    <form className="card form wideform" onSubmit={(e) => {
      e.preventDefault();
      act(async () => {
        const data = { name: form.name, description: form.description, price: Number(form.price), per_user: form.per_user, is_promoted: form.is_promoted, material_ids: form.material_ids };
        if (form.id) await patch(`/products/${form.id}`, data);
        else await post("/products", { ...data, code: form.code, model: form.model, level_id: form.model === "level" ? form.level_id : null });
        setForm(null);
      });
    }}>
      <h2>{form.id ? `${t("edit")}: ${form.code}` : t("newProduct")}</h2>
      <Alert>{code && error(code)}</Alert>
      <div className="grid2">
        {!form.id && <Field label={t("orgCode")} maxLength={30} pattern="[A-Za-z0-9\-]+" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} />}
        <Field label={t("name")} minLength={2} maxLength={120} value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        <Pick label={t("licenseModel")} disabled={!!form.id} value={form.model} options={(["monthly", "package", "level", "school"] as const).map((m) => [m, t(`md_${m}`)] as const)} onChange={(model) => setForm({ ...form, model, per_user: false })} />
        {form.model === "level" && <Pick label={t("p_level")} required disabled={!!form.id} empty={t("choose")} value={form.level_id} options={levels.filter((l) => l.status === "active").map((l) => [l.id, l.name] as const)} onChange={(level_id) => setForm({ ...form, level_id })} />}
        {form.model === "monthly" && <Pick label={t("priceFor")} value={String(form.per_user)} options={[["false", t("perSchoolMonth")], ["true", t("perStudentMonth")]]} onChange={(v) => setForm({ ...form, per_user: v === "true" })} />}
        <Field label={t("pricePerMonth")} type="number" min={0} value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value })} />
      </div>
      <Area label={t("descriptionOpt")} maxLength={500} value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
      <label className="plain"><input type="checkbox" checked={form.is_promoted} onChange={(e) => setForm({ ...form, is_promoted: e.target.checked })} />{t("setPromo")}</label>
      <fieldset><legend>{t("productContent")} ({form.material_ids.length})</legend>
        {books.length === 0 && <p className="muted">{t("noPublishedYet")}</p>}
        <div className="checks">{books.map((b) => <label key={b.id}><input type="checkbox" checked={form.material_ids.includes(b.id)} onChange={(e) => setForm({ ...form, material_ids: e.target.checked ? [...form.material_ids, b.id] : form.material_ids.filter((x) => x !== b.id) })} />{b.name}</label>)}</div>
      </fieldset>
      <p className="muted">{t("productHint")}</p>
      <FormButtons busy={busy || form.material_ids.length === 0} onClose={() => setForm(null)} />
    </form>
  );
  return <><Alert>{code && error(code)}</Alert><Listing rows={rows} columns={columns} testid="product" start="active" statuses={[["active", t("active")], ["inactive", t("inactive")]]} onAdd={() => setForm(EMPTY)} /></>;
}

export default function Catalog() {
  const { t } = useI18n();
  const [me] = useMe();
  const is = (role: string) => !!me?.roles.some((r) => r.role === role);
  const [tab, setTab] = useState<"shop" | "licenses" | "products">("shop");
  const buyers = is("super_admin") || is("foundation") || is("school_admin") || is("principal");
  return (
    <Shell title={t("catalog")} sub={t("catalogSub")} back={{ href: "/", label: t("back") }}>
      <Tabs value={tab} onChange={setTab} items={[["shop", t("tabShop")], ...(buyers ? [["licenses", t("tabLicenses")]] as const : []), ...(is("super_admin") ? [["products", t("tabProducts")]] as const : [])]} />
      {me && tab === "shop" && <Shop />}
      {me && tab === "licenses" && <Licenses />}
      {me && tab === "products" && <Products />}
    </Shell>
  );
}
