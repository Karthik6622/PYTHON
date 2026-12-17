import type { Metadata, Viewport } from "next";
import "./globals.css";
import { HOME_DESC, HOME_TITLE, OG_IMAGE, SHARE_DESC, SITE_NAME, SITE_URL } from "@/lib/seo";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: HOME_TITLE,
  description: HOME_DESC,
  applicationName: SITE_NAME,
  keywords: ["resumenovaai", "ResumeNovaAI", "ResumeNova AI", "ATS checker", "ATS resume checker", "AI resume builder", "resume score checker", "resume analyzer", "ATS friendly resume", "interview preparation", "AI interview preparation", "interview questions generator", "mock interview", "resume optimization"],
  authors: [{ name: SITE_NAME }],
  creator: SITE_NAME,
  publisher: SITE_NAME,
  robots: { index: true, follow: true, googleBot: { index: true, follow: true, "max-image-preview": "large", "max-snippet": -1 } },
  alternates: { canonical: "/" }, // every page sets its own canonical; private pages are also noindex
  openGraph: { type: "website", locale: "en_US", title: HOME_TITLE, description: SHARE_DESC, url: SITE_URL + "/", siteName: SITE_NAME, images: [{ url: OG_IMAGE, width: 1200, height: 630, alt: `${SITE_NAME} – ATS resume checker and AI resume builder` }] },
  twitter: { card: "summary_large_image", title: HOME_TITLE, description: SHARE_DESC, images: [OG_IMAGE] },
  icons: {
    icon: [{ url: "/favicon.ico", sizes: "any" }, { url: "/favicon.svg", type: "image/svg+xml" }, { url: "/icon-48.png", sizes: "48x48", type: "image/png" }, { url: "/icon-192.png", sizes: "192x192", type: "image/png" }],
    shortcut: "/favicon.ico",
    apple: [{ url: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" }],
  },
  formatDetection: { telephone: false },
};export const viewport: Viewport = { themeColor: "#05070f" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link href="https://fonts.googleapis.com/css2?family=Sora:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;700&display=swap" rel="stylesheet" />
      </head>
      <body>{children}</body>
    </html>
  );
}