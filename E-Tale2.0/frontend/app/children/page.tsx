"use client";
import { Children } from "../../lib/children";
import { useI18n } from "../../lib/i18n";
import { useMe } from "../../lib/session";
import { Shell } from "../../lib/ui";

export default function ChildrenPage() {
  const { t } = useI18n();
  const [me] = useMe();
  return <Shell title={t("children")} sub={t("childrenSub")} back={{ href: "/", label: t("back") }}>{me && <Children />}</Shell>;
}
