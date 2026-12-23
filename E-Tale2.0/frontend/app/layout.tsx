import "./globals.css";
import { I18nProvider } from "../lib/i18n";

export const metadata = { title: "E-TALE" };
export const viewport = { width: "device-width", initialScale: 1 };

export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id">
      <head>
        <link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Nunito:wght@400;600;700;800;900&display=swap" />
      </head>
      <body><I18nProvider>{children}</I18nProvider></body>
    </html>
  );
}
