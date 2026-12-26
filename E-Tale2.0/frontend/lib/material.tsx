"use client";
import { useRef, useState } from "react";
import { ApiError, patch, post, upload } from "./api";
import { Key, useI18n } from "./i18n";
import { Area, Badge, money, TagFields, useDates } from "./kit";
import { ACCEPT, Block, Blocks, MediaInfo, untilReady } from "./media";
import { IconButton, Stamps } from "./table";
import { Alert, Field, useAction } from "./ui";

export type Version = { id: string; number: number; status: string; title: string; summary: string | null; difficulty: number; price: number; reject_reason: string | null;
  submitted_at: string | null; reviewed_at: string | null; published_at: string | null; objective_id: string; objective: string; subcompetency: string; skill: string; tag_draft: boolean };
export type MaterialRow = Stamps & { id: string; code: string; name: string; owner: "platform" | "school" | "creator"; owner_name: string; active: "active" | "inactive";
  is_standard: boolean; is_promoted: boolean; status: string; has_live: boolean; skill: string; subcompetency: string; difficulty: number; price: number; version: number; reject_reason: string | null;
  can_edit: boolean; can_submit: boolean; can_withdraw: boolean; can_review: boolean; can_publish: boolean; can_flag: boolean; can_delete: boolean };
export type Material = MaterialRow & { shown: Version & { content: Block[] }; history: Version[]; in_library?: boolean };

type Media = Exclude<Block, { text: string }>["type"];
const MEDIA: Media[] = ["image", "audio", "video", "animation"];

export function MaterialView({ row, children }: { row: Material; children?: React.ReactNode }) {
  const { t } = useI18n();
  const { time } = useDates();
  const v = row.shown;
  return (
    <div className="card wide">
      <div className="line"><h2>{v.title}</h2>{row.history.length > 0 && <Badge kind={row.status}>{t(`ms_${row.status}` as Key)}</Badge>}</div>
      {row.reject_reason && <p className="alert">{t("rejectedBecause")}: {row.reject_reason}</p>}
      <p className="muted">{t("byName")} {row.owner_name} · {t(`sk_${v.skill}` as Key)} · {v.subcompetency} · {v.objective}{v.tag_draft && ` (${t("draftTag")})`} · {t("difficulty")} {v.difficulty}{v.price > 0 && ` · ${money(v.price)} ${t("perStudentMonth")}`}</p>
      {v.summary && <p className="muted">{v.summary}</p>}
      <Blocks blocks={v.content} />
      {row.history.length > 0 && <details><summary>{t("versionHistory")}</summary><ul className="history">
        {row.history.map((h) => <li key={h.id}>{t("version")} {h.number}: {h.title}, {t(`ms_${h.status}` as Key)}{h.price > 0 && `, ${money(h.price)}`}
          <small className="muted">{h.published_at ? `${t("ms_published")} ${time(h.published_at)}` : h.submitted_at ? `${t("ms_submitted")} ${time(h.submitted_at)}` : ""}</small></li>)}
      </ul></details>}
      {children}
    </div>
  );
}

/** MAT-01: editor materi. Media diunggah setelah draf pertama tersimpan, karena menempel pada materinya. */
export function MaterialEditor({ start, priced, justSaved, onSaved, onClose }: { start: Material | null; priced: boolean; justSaved?: boolean; onSaved: (row: Material) => void; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const v = start?.shown;
  const [form, setForm] = useState({ title: v?.title ?? "", summary: v?.summary ?? "", objective_id: v?.objective_id ?? "", difficulty: v?.difficulty ?? 1, price: String(v?.price ?? 0) });
  const [blocks, setBlocks] = useState<Block[]>(v?.content ?? [{ type: "text", text: "" }]);
  const [preview, setPreview] = useState(false);
  const [saved, setSaved] = useState(!!justSaved);
  const [uploading, setUploading] = useState("");
  const pick = useRef<HTMLInputElement>(null);
  const wanted = useRef<Media>("image");
  const change = (next: Block[]) => { setBlocks(next); setSaved(false); };
  const data = (content: Block[]) => ({ ...form, price: priced ? Number(form.price) : 0, content: content.filter((b) => !("text" in b) || b.text.trim()) });
  const store = async (content: Block[]) => {
    const row = start ? await patch<Material>(`/materials/${start.id}`, data(content)) : await post<Material>("/materials", data(content));
    onSaved(row); setSaved(true);
    return row;
  };
  const addMedia = (file: File) => run(async () => {
    const type = wanted.current;
    setUploading(t("uploading"));
    try {
      let media = await upload<MediaInfo>("/media", file, { kind: type, material_id: start!.id });
      if (media.status === "processing") { setUploading(t("compressing")); media = await untilReady(media); }
      if (media.status === "failed") { setUploading(""); throw new ApiError(422, "bad_media"); }
      const next: Block[] = [...blocks, { type, media_id: media.id, caption: "" }];
      setBlocks(next);
      await store(next);
    } finally { setUploading(""); }
  });
  const move = (n: number, by: number) => { const next = [...blocks]; [next[n], next[n + by]] = [next[n + by], next[n]]; change(next); };
  const edit = (n: number, value: Partial<Block>) => change(blocks.map((b, i) => (i === n ? { ...b, ...value } as Block : b)));
  return (
    <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); run(async () => { await store(blocks); }); }}>
      <h2>{start ? `${t("edit")}: ${start.code}` : t("newMaterial")}</h2>
      <Alert>{code && error(code)}</Alert>
      {start?.reject_reason && <p className="alert">{t("rejectedBecause")}: {start.reject_reason}</p>}
      {start?.has_live && start.status === "published" && <p className="muted">{t("newVersionNote")}</p>}
      <Field label={t("title")} minLength={3} maxLength={160} value={form.title} onChange={(e) => { setForm({ ...form, title: e.target.value }); setSaved(false); }} />
      <Area label={t("summaryOpt")} maxLength={500} rows={2} value={form.summary} onChange={(e) => { setForm({ ...form, summary: e.target.value }); setSaved(false); }} />
      <TagFields objective={form.objective_id} difficulty={form.difficulty} onChange={(x) => { setForm({ ...form, ...x }); setSaved(false); }} />
      {priced && <Field label={t("creatorPrice")} type="number" min={0} value={form.price} onChange={(e) => { setForm({ ...form, price: e.target.value }); setSaved(false); }} />}
      <h3>{t("content")}</h3>
      {preview ? <Blocks blocks={blocks} /> : <>
        {blocks.map((b, n) => (
          <div className="block" key={n}>
            <div className="line"><span>{n + 1}. {t(`bl_${b.type}`)}</span>
              <span className="actions">
                <IconButton icon="up" tip={t("moveUp")} name={String(n + 1)} disabled={n === 0} onClick={() => move(n, -1)} />
                <IconButton icon="down" tip={t("moveDown")} name={String(n + 1)} disabled={n === blocks.length - 1} onClick={() => move(n, 1)} />
                <IconButton icon="trash" tip={t("del")} name={String(n + 1)} danger onClick={() => change(blocks.filter((_, i) => i !== n))} />
              </span></div>
            {b.type === "heading" ? <Field label={t("bl_heading")} required={false} maxLength={300} value={b.text} onChange={(e) => edit(n, { text: e.target.value })} />
              : b.type === "text" ? <Area label={t("bl_text")} rows={5} maxLength={20000} value={b.text} onChange={(e) => edit(n, { text: e.target.value })} />
              : "media_id" in b && <><Blocks blocks={[{ ...b, caption: null }]} /><Field label={t("captionOpt")} required={false} maxLength={300} value={b.caption ?? ""} onChange={(e) => edit(n, { caption: e.target.value })} /></>}
          </div>
        ))}
        <div className="addrow">
          {(["heading", "text"] as const).map((type) => <button key={type} type="button" className="chip" onClick={() => change([...blocks, { type, text: "" }])}>+ {t(`bl_${type}`)}</button>)}
          {MEDIA.map((type) => <button key={type} type="button" className="chip" disabled={!start || busy} onClick={() => {
            wanted.current = type;
            pick.current!.accept = ACCEPT[type];
            pick.current!.click();
          }}>+ {t(`bl_${type}`)}</button>)}
          <input ref={pick} type="file" hidden data-testid="media-file" onChange={(e) => { const file = e.target.files?.[0]; e.target.value = ""; if (file) addMedia(file); }} />
        </div>
        <p className="muted">{t(start ? "mediaLimits" : "saveFirst")}</p>
      </>}
      {uploading && <p className="muted" role="status">{uploading}</p>}
      {saved && <p className="ok" role="status">{t("savedNow")}</p>}
      <div className="actions">
        <button className="btn" disabled={busy}>{t("saveDraft")}</button>
        <button type="button" className="linkish" onClick={() => setPreview(!preview)}>{t(preview ? "keepWriting" : "preview")}</button>
        <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>
      </div>
    </form>
  );
}
