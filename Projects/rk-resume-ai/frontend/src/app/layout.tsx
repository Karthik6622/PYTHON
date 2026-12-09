import type { Metadata, Viewport } from "next";
import "./globals.css";

const TITLE = "Free ATS Resume Checker & AI Resume Analyzer | ResumeNova AI";
const DESC = "Check your resume ATS score for free with ResumeNova AI. Analyze your resume, identify missing keywords, and get AI-powered suggestions to improve your resume.";

export const metadata: Metadata = {
  metadataBase: new URL("https://rk-resume-ai.pages.dev"),
  title: TITLE,
  description: DESC,
  robots: { index: true, follow: true },
  alternates: { canonical: "/" },
  openGraph: { type: "website", title: TITLE, description: "Analyze your resume with ResumeNova AI and discover ways to improve your ATS compatibility.", url: "https://rk-resume-ai.pages.dev/", siteName: "ResumeNova AI" },
  icons: { icon: [{ url: "/favicon.svg", type: "image/svg+xml" }], shortcut: "/favicon.svg", apple: "/favicon.svg" },
  applicationName: "ResumeNova AI",
  twitter: { card: "summary", title: "Free ATS Resume Checker | ResumeNova AI", description: "Check your resume and get AI-powered improvement suggestions." },
};
export const viewport: Viewport = { themeColor: "#05070f" };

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