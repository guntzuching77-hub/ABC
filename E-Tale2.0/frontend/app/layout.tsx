import { connection } from "next/server";
import "./globals.css";
import { I18nProvider } from "../lib/i18n";

export const metadata = { title: "E-TALE" };
export const viewport = { width: "device-width", initialScale: 1 };

export default async function Layout({ children }: { children: React.ReactNode }) {
  await connection(); // halaman dibuat per permintaan supaya kode skrip di proxy.ts ikut terpasang
  return (
    <html lang="id">
      <head>
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800;900&display=swap" />
      </head>
      <body><I18nProvider>{children}</I18nProvider></body>
    </html>
  );
}
