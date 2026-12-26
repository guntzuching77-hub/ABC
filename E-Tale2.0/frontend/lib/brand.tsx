"use client";
import { useEffect, useState } from "react";
import { get } from "./api";

export type Brand = { school_id: string; name: string; color: string | null; has_logo: boolean; version: string };

const BASE = process.env.NEXT_PUBLIC_BASE_DOMAIN || "localhost";

/** Nama sekolah di depan alamat, misalnya "smpn1" dari smpn1.localhost. Kosong bila alamat utama. */
export function subdomain(): string {
  const host = window.location.hostname;
  const name = host.endsWith(`.${BASE}`) ? host.slice(0, -BASE.length - 1) : "";
  return /^[a-z0-9-]{3,40}$/.test(name) ? name : "";
}

/** Dipanggil setelah identitas atau sekolah aktif berubah. */
export const refreshBrand = () => window.dispatchEvent(new Event("etale-brand"));

/** Identitas sekolah: dari subdomain di halaman masuk, dari sekolah aktif setelah masuk. */
export function useBrand(app: boolean): { brand: Brand | null; logo: string | null } {
  const [state, setState] = useState<{ brand: Brand | null; logo: string | null }>({ brand: null, logo: null });
  useEffect(() => {
    let stale = false;
    const load = async () => {
      const sub = app ? "" : subdomain();
      if (!app && !sub) return;
      const path = app ? "/my-school" : `/branding/${sub}`;
      const brand = await get<Brand | null>(path).catch(() => null);
      if (!stale) setState({ brand, logo: brand?.has_logo ? `/api${path}/logo?v=${encodeURIComponent(brand.version)}` : null });
    };
    load();
    window.addEventListener("etale-brand", load);
    return () => { stale = true; window.removeEventListener("etale-brand", load); };
  }, [app]);
  return state;
}

/** Warna tulisan yang paling terbaca di atas warna sekolah. */
export function inkOn(color: string): string {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const v = parseInt(color.slice(i, i + 2), 16) / 255;
    return v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4;
  });
  const light = 0.2126 * r + 0.7152 * g + 0.0722 * b;
  const white = 1.05 / (light + 0.05), navy = (light + 0.05) / 0.0675;
  if (Math.max(white, navy) < 4.5) return "#000000"; // warna sedang seperti abu-abu: hanya hitam yang cukup jelas
  return white >= navy ? "#ffffff" : "#0d2440";
}

export const brandStyle = (color?: string | null) =>
  (color ? { "--brand": color, "--brand-ink": inkOn(color), "--brand-glow": inkOn(color) === "#000000" ? "#ffffff" : inkOn(color) } : undefined) as React.CSSProperties | undefined;
