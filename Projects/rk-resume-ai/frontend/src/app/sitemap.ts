import type { MetadataRoute } from "next";
import { PAGES, abs } from "@/lib/seo";

export const dynamic = "force-static"; // required for static export: written to out/sitemap.xml at build time

/** Only real, public, indexable pages. Login, signup, dashboard and other private pages are deliberately left out. */
export default function sitemap(): MetadataRoute.Sitemap {
  const now = new Date();
  return [
    { url: abs("/"), lastModified: now, changeFrequency: "weekly", priority: 1 },
    ...PAGES.map((p) => ({ url: abs(`/${p.slug}/`), lastModified: now, changeFrequency: "monthly" as const, priority: 0.8 })),
  ];
}
