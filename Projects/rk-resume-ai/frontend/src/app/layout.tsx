import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "RK Resume AI — ATS resume checker, optimizer & Naukri profile generator",
  description: "Build smarter resumes with AI. ATS analysis, job matching, truthful resume optimization and Naukri profile generation.",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
