"use client";
import { useEffect, useState } from "react";
import { get, post, put, remove } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Area, Badge, Filter, FormButtons, Page, Tabs, useDates, usePaged } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, Nothing } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

const ROLES = ["student", "parent", "teacher", "school_admin", "principal", "foundation", "material_creator", "super_admin"] as const;
type Faq = { id: string; question: [string, string]; answer: [string, string]; roles?: string[]; question_en?: string | null; answer_en?: string | null; position?: number; published?: boolean };
type FaqForm = { id?: string; roles: string[]; question_id: string; question_en: string; answer_id: string; answer_en: string; position: number; published: boolean; copied?: boolean };
type Asked = { id: string; question: string; answer: string | null; at: string; answered_at: string | null; from: string | null; role: string; school: string | null };
const EMPTY: FaqForm = { roles: [], question_id: "", question_en: "", answer_id: "", answer_en: "", position: 100, published: true };

function EditFaq({ start, onSaved, onClose }: { start: FaqForm; onSaved: () => Promise<void>; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [form, setForm] = useState(start);
  const flip = (role: string) => setForm({ ...form, roles: form.roles.includes(role) ? form.roles.filter((r) => r !== role) : [...form.roles, role] });
  return (
    <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); run(async () => {
      const { id, copied, ...data } = form;
      const body = { ...data, question_en: data.question_en.trim() || null, answer_en: data.answer_en.trim() || null };
      await (id ? put(`/qna/${id}`, body) : post("/qna", body));
      await onSaved();
    }); }}>
      <h2>{t(form.id ? "editFaq" : "newFaq")}</h2>
      {form.copied && <p className="hint">{t("promoteNote")}</p>}
      <Alert>{code && error(code)}</Alert>
      <fieldset className="checks"><legend>{t("faqRoles")}</legend>{ROLES.map((r) => <label key={r}><input type="checkbox" checked={form.roles.includes(r)} onChange={() => flip(r)} />{t(`role_${r}` as Key)}</label>)}</fieldset>
      <Field label={t("questionIndo")} minLength={5} maxLength={300} value={form.question_id} onChange={(e) => setForm({ ...form, question_id: e.target.value })} />
      <Area label={t("answerIndo")} required minLength={2} maxLength={3000} rows={4} value={form.answer_id} onChange={(e) => setForm({ ...form, answer_id: e.target.value })} />
      <Field label={t("questionEng")} required={false} minLength={5} maxLength={300} value={form.question_en} onChange={(e) => setForm({ ...form, question_en: e.target.value })} />
      <Area label={t("answerEng")} minLength={2} maxLength={3000} rows={4} value={form.answer_en} onChange={(e) => setForm({ ...form, answer_en: e.target.value })} />
      <Field label={t("faqPosition")} type="number" min={1} max={9999} value={form.position || ""} onChange={(e) => setForm({ ...form, position: Number(e.target.value) })} />
      <label className="plain"><input type="checkbox" checked={form.published} onChange={(e) => setForm({ ...form, published: e.target.checked })} />{t("faqShown")}</label>
      <FormButtons busy={busy} onClose={onClose} />
    </form>
  );
}

function Faqs({ admin, draft, setDraft }: { admin: boolean; draft: FaqForm | null; setDraft: (f: FaqForm | null) => void }) {
  const { t, error, lang } = useI18n();
  const { busy, code, run } = useAction();
  const n = lang === "id" ? 0 : 1;
  const [rows, setRows] = useState<Faq[] | null>(null);
  const [q, setQ] = useState("");
  const [role, setRole] = useState("");
  const load = async () => setRows(await get<Faq[]>("/qna"));
  useEffect(() => { run(load); }, []); // eslint-disable-line
  const term = q.trim().toLowerCase();
  const found = rows?.filter((r) => `${r.question[n]} ${r.answer[n]}`.toLowerCase().includes(term) && (!role || !r.roles?.length || r.roles.includes(role)));
  const save = (r: Faq, change: Partial<FaqForm>) => put(`/qna/${r.id}`, { roles: r.roles, question_id: r.question[0], question_en: r.question_en, answer_id: r.answer[0], answer_en: r.answer_en, position: r.position, published: r.published, ...change });
  if (draft) return <EditFaq key={draft.id ?? "new"} start={draft} onClose={() => setDraft(null)} onSaved={async () => { await load(); setDraft(null); }} />;
  return <>
    <Alert>{code && error(code)}</Alert>
    <div className="card wide">
      <div className="toolbar">
        <input type="search" aria-label={t("findQuestion")} placeholder={t("findQuestion")} value={q} onChange={(e) => setQ(e.target.value)} />
        {admin && <Filter label={t("role")} value={role} onChange={setRole} options={ROLES.map((r) => [r, t(`role_${r}` as Key)] as const)} all={t("allRoles")} />}
        {admin && <button type="button" className="btn small-btn" onClick={() => setDraft(EMPTY)}>{t("addNew")}</button>}
      </div>
      {found?.length === 0 && <p className="muted">{t(admin ? "noFaqAdmin" : "noFaq")}</p>}
      {found?.map((r) => (
        <details className="faq" key={r.id} data-testid="faq">
          <summary><span>{r.question[n]}</span>{r.published === false && <Badge kind="draft">{t("faqHidden")}</Badge>}</summary>
          <p className="pre">{r.answer[n]}</p>
          {admin && <div className="line">
            <small className="muted">{r.roles?.length ? r.roles.map((x) => t(`role_${x}` as Key)).join(", ") : t("allRoles")}</small>
            <span className="actions tools">
              <IconButton icon="edit" tip={t("edit")} name={r.question[n]} onClick={() => setDraft({ id: r.id, roles: r.roles!, question_id: r.question[0], question_en: r.question_en ?? "", answer_id: r.answer[0], answer_en: r.answer_en ?? "", position: r.position!, published: r.published! })} />
              <IconButton icon={r.published ? "off" : "on"} tip={t(r.published ? "hide" : "show")} name={r.question[n]} disabled={busy} onClick={() => run(async () => { await save(r, { published: !r.published }); await load(); })} />
              <IconButton icon="trash" tip={t("del")} name={r.question[n]} danger disabled={busy} onClick={() => { if (window.confirm(`${r.question[n]}\n${t("confirmDelete")}`)) run(async () => { await remove(`/qna/${r.id}`); await load(); }); }} />
            </span>
          </div>}
        </details>
      ))}
    </div>
  </>;
}

/** Pertanyaan milik pengguna ini, dan form untuk mengirim yang baru. */
function Mine() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const [rows, setRows] = useState<Asked[] | null>(null);
  const [text, setText] = useState("");
  const [sent, setSent] = useState(false);
  const load = async () => setRows((await get<Page<Asked>>("/qna/questions?size=100&desc=true")).items);
  useEffect(() => { run(load); }, []); // eslint-disable-line
  return <>
    <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); setSent(false); run(async () => { await post("/qna/questions", { question: text.trim() }); setText(""); setSent(true); await load(); }); }}>
      <h2>{t("askTitle")}</h2>
      <p className="muted">{t("askNote")}</p>
      <Alert>{code && error(code)}</Alert>
      {sent && <p className="ok" role="status">{t("askSent")}</p>}
      <Area label={t("yourQuestion")} required minLength={5} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="actions"><button className="btn" disabled={busy || text.trim().length < 5}>{t("send")}</button></div>
    </form>
    <div className="card form wideform">
      <h2>{t("myQuestions")}</h2>
      {rows?.length === 0 && <Nothing list="help" />}
      {rows?.map((r) => (
        <article className="org" key={r.id} data-testid="my-question">
          <div className="line"><small className="muted">{time(r.at)}</small><Badge kind={r.answer ? "active" : "pending"}>{t(r.answer ? "hasAnswer" : "waitingAnswer")}</Badge></div>
          <p className="pre"><strong>{r.question}</strong></p>
          {r.answer ? <p className="pre panel">{r.answer}</p>
            : <button type="button" className="linkish left" disabled={busy} onClick={() => { if (window.confirm(t("confirmDelete"))) run(async () => { await remove(`/qna/questions/${r.id}`); await load(); }); }}>{t("del")}</button>}
        </article>
      ))}
    </div>
  </>;
}

/** Super Admin: semua pertanyaan pengguna, dengan nama samaran. */
function Incoming({ onPromote }: { onPromote: (r: Asked) => void }) {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const list = usePaged<Asked>("/qna/questions", { key: "at", desc: false }, { status: "waiting" });
  const [open, setOpen] = useState<Asked | null>(null);
  const [text, setText] = useState("");
  const who = (r: Asked) => [t(`role_${r.role}` as Key), r.school].filter(Boolean).join(" · ");
  const columns: Column<Asked>[] = [
    { label: t("askedText"), render: (r) => <span className="stamp"><strong className="pre">{r.question}</strong>{r.answer && <small className="pre">{t("answerWord")}: {r.answer}</small>}</span> },
    { label: t("fromWhom"), render: (r) => <span className="stamp">{r.from}<small>{who(r)}</small></span> },
    { label: t("h_time"), sort: "at", render: (r) => time(r.at) },
    { label: t("h_status"), render: (r) => <Badge kind={r.answer ? "active" : "pending"}>{t(r.answer ? "hasAnswer" : "waitingAnswer")}</Badge> },
    { label: t("h_actions"), render: (r) => <div className="actions">
      <IconButton icon={r.answer ? "edit" : "send"} tip={t(r.answer ? "editAnswer" : "answerIt")} name={r.question} onClick={() => { setText(r.answer ?? ""); setOpen(r); window.scrollTo({ top: 0 }); }} />
      {r.answer && <IconButton icon="star" tip={t("promoteFaq")} name={r.question} onClick={() => onPromote(r)} />}
      <IconButton icon="trash" tip={t("del")} name={r.question} danger disabled={busy} onClick={() => { if (window.confirm(`${r.question}\n${t("confirmDelete")}`)) run(async () => { await remove(`/qna/questions/${r.id}`); await list.load(); }); }} />
    </div> },
  ];
  return <>
    <Alert>{(code || list.code) && error(code || list.code)}</Alert>
    {open ? (
      <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); run(async () => { await post(`/qna/questions/${open.id}/answer`, { answer: text.trim() }); setOpen(null); await list.load(); }); }}>
        <h2>{t(open.answer ? "editAnswer" : "answerIt")}</h2>
        <p className="muted">{open.from} · {who(open)} · {time(open.at)}</p>
        <p className="pre panel">{open.question}</p>
        <Area label={t("answerWord")} required minLength={2} maxLength={3000} rows={5} value={text} onChange={(e) => setText(e.target.value)} />
        <FormButtons busy={busy} label={t("send")} onClose={() => setOpen(null)} />
      </form>
    ) : (
      <div className="card">
        <div className="toolbar">
          <Filter label={t("h_status")} value={list.filters.status ?? ""} onChange={(v) => list.set("status", v)} options={[["waiting", t("waitingAnswer")], ["answered", t("hasAnswer")]]} all={t("allStatus")} />
          <Filter label={t("role")} value={list.filters.role ?? ""} onChange={(v) => list.set("role", v)} options={ROLES.filter((r) => r !== "super_admin").map((r) => [r, t(`role_${r}` as Key)] as const)} all={t("allRoles")} />
        </div>
        {list.data && <DataTable columns={columns} {...list.table} testid="asked" />}
      </div>
    )}
  </>;
}

/** Menu Tanya Jawab: pertanyaan umum sesuai role, dan pertanyaan pengguna yang dijawab Super Admin. */
export default function Qna() {
  const { t } = useI18n();
  const [me] = useMe();
  const [tab, setTab] = useState<"faq" | "questions">("faq");
  const [draft, setDraft] = useState<FaqForm | null>(null);
  const admin = !!me?.roles.some((r) => r.role === "super_admin");
  useEffect(() => { if (new URLSearchParams(window.location.search).get("tab") === "questions") setTab("questions"); }, []); // dari pemberitahuan
  return (
    <Shell title={t("qna")} sub={t("qnaSub")} back={{ href: "/", label: t("back") }}>
      {me && <>
        <Tabs value={tab} onChange={(v) => { setTab(v); setDraft(null); }} items={[["faq", t("faqTab")], ["questions", t(admin ? "incoming" : "myQuestions")]]} />
        {tab === "faq" ? <Faqs admin={admin} draft={draft} setDraft={setDraft} /> : admin
          ? <Incoming onPromote={(r) => { setDraft({ ...EMPTY, roles: [r.role], question_id: r.question.slice(0, 300), answer_id: r.answer!, copied: true }); setTab("faq"); window.scrollTo({ top: 0 }); }} /> : <Mine />}
      </>}
    </Shell>
  );
}
