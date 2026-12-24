"use client";
import { useEffect, useState } from "react";
import { get, patch } from "./api";
import { useI18n } from "./i18n";
import { SKILLS } from "./kit";
import { Alert, Field, useAction } from "./ui";

type Settings = { teacher_materials: boolean; assessment_repeats: number; selling: "package" | "skill"; shared_teacher: "each" | "once";
  fee_cycle: "monthly" | "yearly"; fee_skills: string };

/** ORG-04. Bagian tagihan hanya bisa diubah Super Admin; role lain melihat nilainya. */
export function SettingsForm({ school, canEdit, isSuper, onClose }: {
  school: { id: string; name: string }; canEdit: boolean; isSuper: boolean; onClose: () => void;
}) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [s, setS] = useState<Settings | null>(null);
  useEffect(() => { run(async () => setS(await get<Settings>(`/schools/${school.id}/settings`))); }, [school.id]); // eslint-disable-line
  return (
    <form className="card form" onSubmit={(e) => {
      e.preventDefault();
      run(async () => {
        await patch(`/schools/${school.id}/settings`, isSuper ? s : { teacher_materials: s!.teacher_materials, assessment_repeats: s!.assessment_repeats });
        onClose();
      });
    }}>
      <h2>{t("settings")}: {school.name}</h2>
      <Alert>{code && error(code)}</Alert>
      {s && (
        <>
          <label className="field">{t("teacherMaterials")}
            <select disabled={!canEdit} value={String(s.teacher_materials)} onChange={(e) => setS({ ...s, teacher_materials: e.target.value === "true" })}>
              <option value="true">{t("yes")}</option><option value="false">{t("no")}</option>
            </select>
          </label>
          <Field label={t("repeats")} type="number" min={1} max={10} disabled={!canEdit} value={s.assessment_repeats || ""}
            onChange={(e) => setS({ ...s, assessment_repeats: Number(e.target.value) })} />
          <label className="field">{t("selling")}
            <select disabled={!isSuper} value={s.selling} onChange={(e) => setS({ ...s, selling: e.target.value as Settings["selling"] })}>
              <option value="package">{t("sellPackage")}</option><option value="skill">{t("sellSkill")}</option>
            </select>
          </label>
          {s.selling === "skill" && (
            <fieldset disabled={!isSuper}><legend>{t("feeSkills")}</legend>
              {SKILLS.map((k) => (
                <label key={k} className="plain"><input type="checkbox" checked={s.fee_skills.split(",").includes(k)} onChange={(e) => setS({ ...s,
                  fee_skills: SKILLS.filter((x) => (x === k ? e.target.checked : s.fee_skills.split(",").includes(x))).join(",") })} />{t(`sk_${k}`)}</label>
              ))}
            </fieldset>
          )}
          <label className="field">{t("feeCycle")}
            <select disabled={!isSuper} value={s.fee_cycle} onChange={(e) => setS({ ...s, fee_cycle: e.target.value as Settings["fee_cycle"] })}>
              <option value="monthly">{t("monthly")}</option><option value="yearly">{t("yearly")}</option>
            </select>
          </label>
          <label className="field">{t("sharedTeacher")}
            <select disabled={!isSuper} value={s.shared_teacher} onChange={(e) => setS({ ...s, shared_teacher: e.target.value as Settings["shared_teacher"] })}>
              <option value="each">{t("countEach")}</option><option value="once">{t("countOnce")}</option>
            </select>
          </label>
          {!isSuper && <p className="muted">{t("billingLocked")}</p>}
          <p className="muted">{t("settingsNote")}</p>
        </>
      )}
      <div className="actions">
        {canEdit && <button className="btn" disabled={busy || !s}>{t("saveChanges")}</button>}
        <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>
      </div>
    </form>
  );
}
