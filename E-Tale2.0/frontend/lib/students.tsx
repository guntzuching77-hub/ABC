"use client";
import { useEffect, useState } from "react";
import { get, post } from "./api";
import { useI18n } from "./i18n";
import { Area, FormButtons, Pick, today } from "./kit";
import { Alert, Field, useAction } from "./ui";

export type Room = { id: string; name: string; students: number };
export type Pupil = { id: string; name: string };
type Shelf = { id: string; code: string; name: string };

/** Memilih satu kelas atau beberapa siswa yang diajar guru ini. */
export function useRecipients(fixed?: Pupil) {
  const { t } = useI18n();
  const [rooms, setRooms] = useState<Room[]>([]);
  const [pupils, setPupils] = useState<Pupil[]>([]);
  const [room, setRoom] = useState("");
  const [some, setSome] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  useEffect(() => { if (!fixed) get<{ classes: Room[] }>("/teaching").then((x) => setRooms(x.classes)).catch(() => {}); }, []); // eslint-disable-line
  useEffect(() => { setChosen([]); setPupils([]); if (room) get<{ students: Pupil[] }>(`/teaching?class_id=${room}`).then((x) => setPupils(x.students)).catch(() => {}); }, [room]);
  const field = fixed ? <p className="muted">{t("toWhom")}: <b>{fixed.name}</b></p> : <>
    <Pick label={t("toWhom")} required value={room} empty={t("choose")} options={rooms.map((r) => [r.id, `${r.name} (${r.students})`] as const)} onChange={setRoom} />
    {room && <fieldset><label className="plain"><input type="radio" name="whom" checked={!some} onChange={() => setSome(false)} />{t("wholeClass")}</label>
      <label className="plain"><input type="radio" name="whom" checked={some} onChange={() => setSome(true)} />{t("someStudents")}</label></fieldset>}
    {room && some && <div className="checks">{pupils.map((p) => <label key={p.id}><input type="checkbox" checked={chosen.includes(p.id)}
      onChange={() => setChosen(chosen.includes(p.id) ? chosen.filter((x) => x !== p.id) : [...chosen, p.id])} />{p.name}</label>)}</div>}
  </>;
  const target = fixed ? { student_ids: [fixed.id] } : some ? { student_ids: chosen } : { class_id: room };
  return { field, target, ready: !!fixed || (some ? chosen.length > 0 : !!room) };
}

/** LRN-06, NTF-04: beri materi ke kelas atau siswa; rekomendasi untuk satu siswa wajib beralasan. */
export function TaskForm({ pupil, onSaved, onClose }: { pupil?: Pupil; onSaved: () => void; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const to = useRecipients(pupil);
  const [shelf, setShelf] = useState<Shelf[]>([]);
  const [form, setForm] = useState({ material_id: "", due_on: "", note: "" });
  const [q, setQ] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => run(async () => setShelf((await get<{ items: Shelf[] }>(`/library?size=100&sort=name&desc=false&q=${encodeURIComponent(q)}`)).items)), 250);
    return () => clearTimeout(timer);
  }, [q]); // eslint-disable-line
  return (
    <form className="card form" onSubmit={(e) => { e.preventDefault(); run(async () => {
      await post("/tasks", { kind: pupil ? "recommendation" : "task", material_id: form.material_id, due_on: form.due_on || null, note: form.note.trim() || null, ...to.target });
      onSaved();
    }); }}>
      <h2>{t(pupil ? "recommend" : "newTask")}</h2>
      <Alert>{code && error(code)}</Alert>
      {to.field}
      <Field label={t("findCode")} type="search" required={false} value={q} onChange={(e) => setQ(e.target.value)} />
      <Pick label={t("chooseMaterial")} required value={form.material_id} empty={t("choose")} options={shelf.map((m) => [m.id, `${m.code} ${m.name}`] as const)} onChange={(v) => setForm({ ...form, material_id: v })} />
      <Field label={t("dueOn")} type="date" required={false} min={today()} value={form.due_on} onChange={(e) => setForm({ ...form, due_on: e.target.value })} />
      <Area label={t(pupil ? "whyRecommend" : "noteOpt")} required={!!pupil} maxLength={500} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
      <FormButtons busy={busy || !to.ready} label={t("send")} onClose={onClose} />
    </form>
  );
}

export function MessageForm({ pupil, onSent, onClose }: { pupil?: Pupil; onSent: (n: number) => void; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const to = useRecipients(pupil);
  const [body, setBody] = useState("");
  return (
    <form className="card form" onSubmit={(e) => { e.preventDefault(); run(async () => { const { students } = await post<{ students: number }>("/messages", { body: body.trim(), ...to.target }); onSent(students); }); }}>
      <h2>{t("sendMessage")}</h2><p className="muted">{t("messageNote")}</p>
      <Alert>{code && error(code)}</Alert>
      {to.field}
      <Area label={t("message")} required maxLength={2000} rows={5} value={body} onChange={(e) => setBody(e.target.value)} />
      <FormButtons busy={busy || !to.ready} label={t("send")} onClose={onClose} />
    </form>
  );
}
