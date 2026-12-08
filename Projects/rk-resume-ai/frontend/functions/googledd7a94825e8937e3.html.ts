// Serves Google's verification file at its exact URL. Cloudflare Pages otherwise redirects "*.html" to the extensionless path,
// and Google's verifier expects a direct 200. The body is identical to public/googledd7a94825e8937e3.html.
export const onRequestGet = () =>
  new Response("google-site-verification: googledd7a94825e8937e3.html", { headers: { "Content-Type": "text/html; charset=utf-8", "Cache-Control": "public, max-age=3600" } });
