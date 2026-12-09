import type { Metadata } from "next";
export const metadata: Metadata = { title: "Dashboard | ResumeNova AI", robots: { index: false, follow: false }, alternates: { canonical: "/dashboard/" } };
export default function Layout({ children }: { children: React.ReactNode }) { return children; }
