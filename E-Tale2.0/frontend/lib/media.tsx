"use client";
import { useEffect, useState } from "react";
import { get } from "./api";
import { useI18n } from "./i18n";

export type MediaKind = "image" | "audio" | "video" | "animation" | "recording";
export type MediaInfo = { id: string; kind: MediaKind; status: "processing" | "ready" | "failed"; size: number | null; low_size: number | null; seconds: number | null };
export type Block = { type: "heading" | "text"; text: string } | { type: "image" | "audio" | "video" | "animation"; media_id: string; caption?: string | null };

const KEY = "etale-hemat";

/** Pilihan kualitas rendah, diingat di browser ini. Internet lambat atau mode hemat data: langsung hemat. */
export function useSaver() {
  const [saver, setSaver] = useState(false);
  useEffect(() => {
    let kept: string | null = null;
    try { kept = localStorage.getItem(KEY); } catch {}
    const net = (navigator as { connection?: { saveData?: boolean; effectiveType?: string } }).connection;
    setSaver(kept ? kept === "1" : !!net?.saveData || ["slow-2g", "2g", "3g"].includes(net?.effectiveType ?? ""));
  }, []);
  return [saver, (on: boolean) => { setSaver(on); try { localStorage.setItem(KEY, on ? "1" : "0"); } catch {} }] as const;
}

export function SaverToggle({ value, onChange }: { value: boolean; onChange: (on: boolean) => void }) {
  const { t } = useI18n();
  return <label className="plain"><input type="checkbox" checked={value} onChange={(e) => onChange(e.target.checked)} />{t("saveData")}</label>;
}

export function MediaPlayer({ id, kind, saver, caption }: { id: string; kind: MediaKind; saver: boolean; caption?: string | null }) {
  const { t } = useI18n();
  const [broken, setBroken] = useState(false);
  const src = `/api/media/${id}/file?q=${saver ? "low" : "full"}`;
  useEffect(() => setBroken(false), [src]);
  if (broken) return <p className="alert">{t("mediaBroken")} <button type="button" className="linkish" onClick={() => setBroken(false)}>{t("tryAgain")}</button></p>;
  const fail = () => setBroken(true);
  return (
    <figure className="media">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {kind === "image" && <img src={src} alt={caption ?? ""} loading="lazy" onError={fail} />}
      {(kind === "audio" || kind === "recording") && <audio key={src} src={src} controls preload="metadata" onError={fail} />}
      {kind === "video" && <video key={src} src={src} controls playsInline preload="metadata" onError={fail} />}
      {kind === "animation" && <video key={src} src={src} loop muted playsInline controls onError={fail}
        autoPlay={typeof matchMedia === "undefined" || !matchMedia("(prefers-reduced-motion: reduce)").matches} />}
      {caption && <figcaption>{caption}</figcaption>}
    </figure>
  );
}

/** Isi materi seperti yang dilihat pemakai. */
export function Blocks({ blocks }: { blocks: Block[] }) {
  const { t } = useI18n();
  const [saver, setSaver] = useSaver();
  const hasMedia = blocks.some((b) => "media_id" in b);
  return (
    <div className="blocks">
      {hasMedia && <SaverToggle value={saver} onChange={setSaver} />}
      {blocks.length === 0 && <p className="muted">{t("empty")}</p>}
      {blocks.map((b, n) => b.type === "heading" ? <h3 key={n}>{b.text}</h3>
        : b.type === "text" ? <p key={n}>{b.text}</p>
        : "media_id" in b && <MediaPlayer key={n} id={b.media_id} kind={b.type} saver={saver} caption={b.caption} />)}
    </div>
  );
}

/** Menunggu kompresi di server selesai. */
export async function untilReady(media: MediaInfo): Promise<MediaInfo> {
  let state = media;
  for (let wait = 1000; state.status === "processing"; wait = Math.min(wait * 1.5, 10_000)) {
    await new Promise((done) => setTimeout(done, wait));
    state = await get<MediaInfo>(`/media/${media.id}`);
  }
  return state;
}

export const ACCEPT: Record<Exclude<MediaKind, "recording">, string> = {
  image: "image/png,image/jpeg,image/webp", audio: "audio/*", video: "video/mp4,video/quicktime,video/webm,video/x-matroska",
  animation: "image/gif,video/mp4,video/webm",
};
