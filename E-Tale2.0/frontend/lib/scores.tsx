"use client";
import { useEffect, useState } from "react";
import { get } from "./api";
import { useI18n } from "./i18n";
import { useTitle } from "./learning";
import { ScoreList, Scores, useDates } from "./kit";

type Score = { id: string; name: string; number: number; status: string; submitted_at: string | null; scores: Scores | null };

/** Nilai assessment anak untuk orang tua, tanpa isi soal. */
export function ChildScores({ id }: { id: string }) {
  const { t } = useI18n();
  const { time } = useDates();
  const title = useTitle();
  const [rows, setRows] = useState<Score[]>([]);
  useEffect(() => { get<Score[]>(`/children/${id}/scores`).then(setRows).catch(() => {}); }, [id]);
  if (!rows.length) return null;
  return (
    <ul className="history">
      {rows.map((r) => (
        <li key={r.id}><strong>{title(r.name)}</strong> ({t("attempt")} {r.number}): {r.status === "submitted" ? <ScoreList scores={r.scores} /> : t("at_in_progress")}
          {r.submitted_at && <small className="muted">{time(r.submitted_at)}</small>}</li>
      ))}
    </ul>
  );
}
