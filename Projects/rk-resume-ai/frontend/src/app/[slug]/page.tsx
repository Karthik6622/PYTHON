import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { SeoPage } from "@/components/seopage";
import { OG_IMAGE, PAGES, SITE_NAME, pageBySlug, pageUrl } from "@/lib/seo";

export const dynamicParams = false; // static export: only the pages listed below exist
export const generateStaticParams = () => PAGES.map((p) => ({ slug: p.slug }));

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }): Promise<Metadata> {
  const p = pageBySlug((await params).slug);
  if (!p) return {};
  return {
    title: p.title,
    description: p.description,
    alternates: { canonical: `/${p.slug}/` },
    robots: { index: true, follow: true },
    openGraph: { type: "website", title: p.title, description: p.description, url: pageUrl(p.slug), siteName: SITE_NAME, images: [{ url: OG_IMAGE, width: 1200, height: 630, alt: SITE_NAME }] },
    twitter: { card: "summary_large_image", title: p.title, description: p.description, images: [OG_IMAGE] },
  };
}

export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const p = pageBySlug((await params).slug);
  if (!p) notFound();
  return <SeoPage page={p} />;
}
