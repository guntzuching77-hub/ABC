"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, get } from "./api";

export type Me = {
  id: string; name: string; roles: { role: string; school: string | null }[];
  schools: { id: string; name: string }[]; active_school_id: string | null;
  permissions: Record<string, string>; must_change_password: boolean;
  billing: { level: "ok" | "warning" | "read_only" | "hidden" | "blocked"; days_late: number | null };
};

/** Pengguna yang sedang masuk. Mengalihkan ke login atau ganti password bila perlu. */
export function useMe(fail: () => void = () => {}) {
  const router = useRouter();
  const [me, setMe] = useState<Me | null>(null);
  useEffect(() => {
    get<Me>("/auth/me").then((who) => {
      if (who.must_change_password) router.replace("/password");
      else setMe(who);
    }).catch((e) => { if (e instanceof ApiError && e.status === 401) router.replace("/login"); else fail(); });
  }, []); // eslint-disable-line
  return [me, setMe] as const;
}
