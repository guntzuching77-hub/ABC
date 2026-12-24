"use client";
import { useEffect, useRef, useState } from "react";
import { useI18n } from "./i18n";
import { MediaPlayer } from "./media";

/** Rekam suara dari browser. Hasilnya langsung diserahkan untuk dikirim. */
export function Recorder({ max, saved, local, onRecorded, onBusy }: { max: number; saved: string | null; local: Blob | null; onRecorded: (b: Blob) => void; onBusy: (on: boolean) => void }) {
  const { t } = useI18n();
  const recorder = useRef<MediaRecorder | null>(null);
  const [seconds, setSeconds] = useState<number | null>(null);
  const [problem, setProblem] = useState("");
  const [url, setUrl] = useState("");
  useEffect(() => {
    if (!local) { setUrl(""); return; }
    const made = URL.createObjectURL(local);
    setUrl(made);
    return () => URL.revokeObjectURL(made);
  }, [local]);
  useEffect(() => () => { if (recorder.current?.state === "recording") recorder.current.stop(); }, []);
  useEffect(() => {
    if (seconds === null) return;
    if (seconds >= max) { recorder.current?.stop(); return; }
    const timer = setTimeout(() => setSeconds(seconds + 1), 1000);
    return () => clearTimeout(timer);
  }, [seconds, max]);
  const start = async () => {
    setProblem("");
    if (!navigator.mediaDevices || typeof MediaRecorder === "undefined") { setProblem(t("micUnsupported")); return; }
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { setProblem(t("micDenied")); return; }
    const type = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg"].find((x) => MediaRecorder.isTypeSupported(x));
    const made = new MediaRecorder(stream, type ? { mimeType: type, audioBitsPerSecond: 48_000 } : undefined);
    const parts: Blob[] = [];
    made.ondataavailable = (e) => { if (e.data.size) parts.push(e.data); };
    made.onstop = () => {
      stream.getTracks().forEach((x) => x.stop());
      setSeconds(null); onBusy(false);
      if (parts.length) onRecorded(new Blob(parts, { type: made.mimeType }));
    };
    recorder.current = made;
    made.start();
    setSeconds(0); onBusy(true);
  };
  return (
    <div className="options">
      {problem && <p className="alert" role="alert">{problem}</p>}
      {seconds !== null ? <>
        <p className="recording-now" role="status">● {t("recordingNow")} {seconds} / {max} {t("secondsUnit")}</p>
        <button type="button" className="btn" onClick={() => recorder.current?.stop()}>{t("stopRecording")}</button>
      </> : <button type="button" className="btn" onClick={start}>{t(saved || local ? "recordAgain" : "startRecording")}</button>}
      {seconds === null && (url ? <audio src={url} controls /> : saved && <MediaPlayer id={saved} kind="recording" saver />)}
      <small className="muted">{t("maxSeconds")}: {max}</small>
    </div>
  );
}
