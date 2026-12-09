import type { MetadataRoute } from "next";
import { abs } from "@/lib/seo";

export const dynamic = "force-static"; // required for static export: written to out/robots.txt at build time

/** Public pages are open to every crawler. The signed-in app and the API are not crawled; private pages also carry a noindex tag. */
export default function robots(): MetadataRoute.Robots {
  return {
    rules: [{ userAgent: "*", allow: "/", disallow: ["/api/", "/dashboard/"] }],
    sitemap: abs("/sitemap.xml"),
    host: abs("/"),
  };
}
