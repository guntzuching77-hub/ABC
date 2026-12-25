"use client";
import { useEffect, useState } from "react";
import { get, post, put } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Area, Badge, FormButtons, Pick, Tabs, Tag, useDates, useSkills } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Kind = "engine" | "writing" | "speaking";
type Value = number | boolean | number[];
type EngineValues = Record<string, Record<string, Value>>;
type RubricValues = { dimensions: { key: string; name: string; name_en: string; weight: number }[]; descriptors: Record<string, string> };
type Version = { id: string; number: number; values: EngineValues | RubricValues; effective_at: string; reason: string; active: boolean; is_draft: boolean; approved_by: string | null; approved_at: string | null;
  approved_note: string | null; created_by: string | null };
type Config = { kind: Kind; tbd: string[]; items: Version[] };
type Gap = { gap: number | null; correlation: number | null; qwk: number | null };
type Agreement = { samples: number; needed: number; max_gap: number; total: Gap; dimensions: (Gap & { key: string })[]; verdict: "not_enough" | "pass" | "fail" };

const shown = (v: Value, yes: string, no: string) => (Array.isArray(v) ? v.join(", ") : typeof v === "boolean" ? (v ? yes : no) : String(v));

function EngineForm({ values, tbd, onChange }: { values: EngineValues; tbd: string[]; onChange: (v: EngineValues) => void }) {
  const { t } = useI18n();
  return <>{Object.entries(values).map(([group, rows]) => (
    <fieldset key={group} className="params"><legend>{t(`gr_${group}` as Key)}</legend>{Object.entries(rows).map(([key, v]) => {
      const label = `${t(`c_${key}` as Key)}${tbd.includes(`${group}.${key}`) ? " *" : ""}`;
      const set = (x: Value) => onChange({ ...values, [group]: { ...rows, [key]: x } });
      return typeof v === "boolean" ? <label key={key} className="plain"><input type="checkbox" checked={v} onChange={(e) => set(e.target.checked)} />{label}</label>
        : Array.isArray(v) ? <Field key={key} label={label} pattern="\d+(\s*,\s*\d+)*" defaultValue={v.join(", ")} onChange={(e) => set(e.target.value.split(",").map(Number).filter((n) => n > 0))} />
        : <Field key={key} label={label} type="number" step="any" value={Number.isNaN(v) ? "" : v} onChange={(e) => set(e.target.valueAsNumber)} />;
    })}</fieldset>
  ))}</>;
}

function RubricForm({ values, onChange }: { values: RubricValues; onChange: (v: RubricValues) => void }) {
  const { t, lang } = useI18n();
  return <>
    <fieldset className="params"><legend>{t("weight")} (%)</legend>{values.dimensions.map((d, n) => <Field key={d.key} label={lang === "id" ? d.name : d.name_en} type="number" min={1} max={100} value={Number.isNaN(d.weight) ? "" : d.weight}
      onChange={(e) => onChange({ ...values, dimensions: values.dimensions.map((x, i) => (i === n ? { ...x, weight: e.target.valueAsNumber } : x)) })} />)}</fieldset>
    <h3>{t("meaning")}</h3>
    {Object.keys(values.descriptors).sort((a, b) => Number(a) - Number(b)).map((s) => <Area key={s} label={s} required rows={2} maxLength={500} value={values.descriptors[s]} onChange={(e) => onChange({ ...values, descriptors: { ...values.descriptors, [s]: e.target.value } })} />)}
  </>;
}

/** ADP-04, RUB-01: setiap perubahan membuat versi baru; versi lama tidak pernah diubah. */
function Versions({ kind }: { kind: Kind }) {
  const { t, error, lang } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const [data, setData] = useState<Config | null>(null);
  const [draft, setDraft] = useState<EngineValues | RubricValues | null>(null);
  const [reason, setReason] = useState("");
  const [approving, setApproving] = useState(0);
  const [expert, setExpert] = useState({ approved_by: "", note: "" });
  useEffect(() => { setDraft(null); setData(null); setApproving(0); run(async () => setData(await get<Config>(`/config/${kind}`))); }, [kind]); // eslint-disable-line
  if (!data) return <Alert>{code && error(code)}</Alert>;
  const active = data.items.find((v) => v.active)!;
  return <>
    <Alert>{code && error(code)}</Alert>
    {active.is_draft && <p className="hint">{t("draftNote")}</p>}
    {draft ? (
      <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); run(async () => { setData(await post<Config>(`/config/${kind}`, { values: draft, reason: reason.trim() })); setDraft(null); setReason(""); }); }}>
        <h2>{t("newVersion")}</h2><p className="muted">{t("effectiveNote")}</p>
        {kind === "engine" ? <EngineForm values={draft as EngineValues} tbd={data.tbd} onChange={setDraft} /> : <RubricForm values={draft as RubricValues} onChange={setDraft} />}
        <Area label={t("versionReason")} required minLength={5} maxLength={500} value={reason} onChange={(e) => setReason(e.target.value)} />
        <FormButtons busy={busy} onClose={() => setDraft(null)} />
      </form>
    ) : <div className="card">
      <div className="line"><h2>{t("activeNow")}: {t("version")} {active.number}</h2><button type="button" className="btn small-btn" onClick={() => setDraft(structuredClone(active.values))}>{t("newVersion")}</button></div>
      {kind === "engine" ? <div className="paramlist">{Object.entries(active.values as EngineValues).map(([group, rows]) => <section key={group}><h3>{t(`gr_${group}` as Key)}</h3><dl>{Object.entries(rows).map(([k, v]) => (
        <div key={k}><dt>{t(`c_${k}` as Key)}{data.tbd.includes(`${group}.${k}`) && " *"}</dt><dd>{shown(v, t("yes"), t("no"))}</dd></div>))}</dl></section>)}</div>
        : <><dl className="facts">{(active.values as RubricValues).dimensions.map((d) => <div key={d.key}><dt>{lang === "id" ? d.name : d.name_en}</dt><dd>{d.weight}%</dd></div>)}</dl>
          <ul className="history">{Object.entries((active.values as RubricValues).descriptors).sort(([a], [b]) => Number(a) - Number(b)).map(([s, text]) => <li key={s}><b>{s}</b>: {text}</li>)}</ul></>}
    </div>}
    <div className="card"><h2>{t("versions")}</h2>{data.items.map((v) => (
      <div className="org" key={v.id} data-testid="config-version">
        <div className="line"><strong>{t("version")} {v.number}</strong><span>{v.active && <Badge kind="active">{t("activeNow")}</Badge>} <Badge kind={v.is_draft ? "pending" : "ready"}>{v.is_draft ? t("draftVersion") : `${t("approvedBy")} ${v.approved_by}`}</Badge></span></div>
        <span className="muted">{time(v.effective_at)}{v.created_by && `, ${v.created_by}`}: {v.reason}</span>
        {v.approved_note && <span className="muted">{v.approved_note}</span>}
        {v.is_draft && approving !== v.number && <button type="button" className="linkish left" onClick={() => { setApproving(v.number); setExpert({ approved_by: "", note: "" }); }}>{t("approveIt")}</button>}
        {approving === v.number && <form className="panel" onSubmit={(e) => { e.preventDefault(); run(async () => { setData(await post<Config>(`/config/${kind}/${v.number}/approve`, { approved_by: expert.approved_by.trim(), note: expert.note.trim() || null })); setApproving(0); }); }}>
          <Field label={t("expertName")} minLength={3} maxLength={120} value={expert.approved_by} onChange={(e) => setExpert({ ...expert, approved_by: e.target.value })} />
          <Area label={t("noteOpt")} maxLength={500} value={expert.note} onChange={(e) => setExpert({ ...expert, note: e.target.value })} />
          <FormButtons busy={busy} label={t("approveIt")} onClose={() => setApproving(0)} /></form>}
      </div>
    ))}</div>
  </>;
}

function Prerequisites() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const skills = useSkills();
  const [tags, setTags] = useState<Tag[]>([]);
  const [graph, setGraph] = useState<Record<string, string[]>>({});
  const [skill, setSkill] = useState("grammar");
  const [sub, setSub] = useState("");
  const [needs, setNeeds] = useState<string[]>([]);
  const [saved, setSaved] = useState(false);
  useEffect(() => { run(async () => { const [a, b] = await Promise.all([get<Tag[]>("/objectives"), get<Record<string, string[]>>("/prerequisites")]); setTags(a); setGraph(b); }); }, []); // eslint-disable-line
  const all = [...new Map(tags.map((x) => [x.subcompetency_id, { id: x.subcompetency_id, name: x.subcompetency, skill: x.skill }])).values()];
  const choose = (id: string) => { setSub(id); setNeeds(graph[id] ?? []); setSaved(false); };
  return (
    <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); run(async () => { await put(`/subcompetencies/${sub}/prerequisites`, { requires: needs }); setGraph({ ...graph, [sub]: needs }); setSaved(true); }); }}>
      <p className="muted">{t("prerequisiteNote")}</p>
      <Alert>{code && error(code)}</Alert>
      <div className="grid2"><Pick label={t("skill")} value={skill} options={skills} onChange={(v) => { setSkill(v); choose(""); }} />
        <Pick label={t("chooseSub")} required value={sub} empty={t("choose")} options={all.filter((x) => x.skill === skill).map((x) => [x.id, `${x.name}${graph[x.id]?.length ? ` (${graph[x.id].length})` : ""}`] as const)} onChange={choose} /></div>
      {sub && <fieldset className="checks"><legend>{t("requires")}</legend>{all.filter((x) => x.id !== sub).map((x) => <label key={x.id}><input type="checkbox" checked={needs.includes(x.id)}
        onChange={() => { setSaved(false); setNeeds(needs.includes(x.id) ? needs.filter((i) => i !== x.id) : [...needs, x.id]); }} />{x.name} <small className="muted">{t(`sk_${x.skill}`)}</small></label>)}</fieldset>}
      {saved && <p className="ok" role="status">{t("savedNow")}</p>}
      {sub && <div className="actions"><button className="btn" disabled={busy}>{t("saveChanges")}</button></div>}
    </form>
  );
}

function Calibration() {
  const { t, error } = useI18n();
  const { code, run } = useAction();
  const [data, setData] = useState<Partial<Record<"writing" | "speaking", Agreement>>>({});
  useEffect(() => { run(async () => { const [writing, speaking] = await Promise.all([get<Agreement>("/calibration/writing"), get<Agreement>("/calibration/speaking")]); setData({ writing, speaking }); }); }, []); // eslint-disable-line
  return <><p className="muted">{t("calibrationNote")}</p><Alert>{code && error(code)}</Alert>
    {(["writing", "speaking"] as const).map((k) => data[k] && <div className="card" key={k} data-testid={`calibration-${k}`}>
      <div className="line"><h2>{t(`cf_${k}`)}</h2><Badge kind={data[k].verdict === "pass" ? "active" : data[k].verdict === "fail" ? "overdue" : "pending"}>{t(`v_${data[k].verdict}`)}</Badge></div>
      <dl className="facts">{([["samples", `${data[k].samples} / ${data[k].needed}`], ["gap", data[k].total.gap ?? "–"], ["c_max_gap", data[k].max_gap], ["correlation", data[k].total.correlation ?? "–"], ["qwk", data[k].total.qwk ?? "–"]] as const).map(([l, v]) => <div key={l}><dt>{t(l)}</dt><dd>{v}</dd></div>)}</dl>
      {data[k].samples > 0 && <ul className="history">{data[k].dimensions.map((d) => <li key={d.key}>{d.key}: {t("gap").toLowerCase()} {d.gap ?? "–"}, QWK {d.qwk ?? "–"}</li>)}</ul>}
    </div>)}</>;
}

export default function EnginePage() {
  const { t } = useI18n();
  const [me] = useMe();
  const [tab, setTab] = useState<Kind | "prerequisites" | "calibration">("engine");
  return (
    <Shell title={t("engine")} sub={t("engineSub")} back={{ href: "/", label: t("back") }}>
      {me && <>
        <Tabs value={tab} onChange={setTab} items={(["engine", "writing", "speaking", "prerequisites", "calibration"] as const).map((k) => [k, t(`cf_${k}`)] as const)} />
        {tab === "prerequisites" ? <Prerequisites /> : tab === "calibration" ? <Calibration /> : <Versions key={tab} kind={tab} />}
      </>}
    </Shell>
  );
}
