"use client";
import { useEffect, useState } from "react";
import { get } from "./api";
import { useI18n } from "./i18n";
import type { Stamps } from "./table";

export type Level = Stamps & { id: string; code: string; name: string; grade_from: number | null; grade_to: number | null; status: "active" | "inactive"; in_use?: boolean };

export function useLevels(ready = true) {
  const [levels, setLevels] = useState<Level[]>([]);
  useEffect(() => { if (ready) get<Level[]>("/levels").then(setLevels).catch(() => {}); }, [ready]);
  return levels;
}

export const gradesOf = (level?: Level) =>
  level?.grade_from && level.grade_to ? Array.from({ length: level.grade_to - level.grade_from + 1 }, (_, i) => level.grade_from! + i) : [];

/** Pilihan jenjang dan grade untuk kelas. Jenjang nonaktif hanya tampil bila memang sudah dipakai kelas itu. */
export function LevelGrade({ levels, levelId, grade, onChange }: {
  levels: Level[]; levelId: string; grade: number | null; onChange: (level_id: string, grade: number | null) => void;
}) {
  const { t } = useI18n();
  const grades = gradesOf(levels.find((l) => l.id === levelId));
  return (
    <>
      <label className="field">{t("p_level")}
        <select required value={levelId} onChange={(e) => onChange(e.target.value, gradesOf(levels.find((l) => l.id === e.target.value))[0] ?? null)}>
          <option value="">{t("choose")}</option>
          {levels.filter((l) => l.status === "active" || l.id === levelId).map((l) => <option key={l.id} value={l.id}>{l.code} – {l.name}</option>)}
        </select>
      </label>
      {grades.length > 0 && (
        <label className="field">{t("grade")}
          <select value={grade ?? ""} onChange={(e) => onChange(levelId, Number(e.target.value))}>
            {grades.map((g) => <option key={g}>{g}</option>)}
          </select>
        </label>
      )}
    </>
  );
}
