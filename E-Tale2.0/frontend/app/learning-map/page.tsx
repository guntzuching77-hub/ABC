"use client";
import { useEffect, useState } from "react";
import { get } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Tabs } from "../../lib/kit";
import { BadgeList, LearningMap, MapItem, MapView, Progress, ProgressView } from "../../lib/learning";
import { useMe } from "../../lib/session";
import { Job, Reschedule, Study } from "../../lib/study";
import { Alert, Shell, useAction } from "../../lib/ui";

export default function MyMap() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [tab, setTab] = useState<"map" | "progress" | "badges">("map");
  const [map, setMap] = useState<LearningMap | null>(null);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [badges, setBadges] = useState<Progress["badges"]>([]);
  const [job, setJob] = useState<Job | null>(null);
  const [move, setMove] = useState<MapItem | null>(null);
  const load = async () => {
    const [m, p, b] = await Promise.all([get<LearningMap>("/my/learning-map"), get<Progress>("/my/progress"), get<Progress["badges"]>("/my/badges")]);
    setMap(m); setProgress(p); setBadges(b);
  };
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  if (job) return <Study job={job} onClose={() => { setJob(null); run(load); }} />;
  return (
    <Shell title={t("learning-map")} sub={t("mapSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      <Tabs value={tab} onChange={setTab} items={[["map", t("learning-map")], ["progress", t("progress")], ["badges", t("badges")]]} />
      {move && <Reschedule key={move.id} name={move.name} path={`/my/map/${move.id}/reschedule`} onDone={async () => { await load(); setMove(null); }} onClose={() => setMove(null)} />}
      {tab === "map" && map && <MapView data={map} busy={busy} onReschedule={setMove} onAct={(i, skill) => {
        if (i.action === "placement") setJob({ mode: "placement", skill });
        else if (i.action === "assessment" || i.action === "review") setJob({ mode: "check", skill, sub: i.id });
        else if (i.material) setJob({ material: i.material.id });
        else setJob({ mode: "practice", skill, sub: i.id });
      }} />}
      {tab === "progress" && progress && <ProgressView data={progress} />}
      {tab === "badges" && <div className="card"><BadgeList rows={badges} /></div>}
    </Shell>
  );
}
