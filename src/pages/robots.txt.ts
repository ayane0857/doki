import type { APIRoute } from "astro";
import { sitemapPath } from "../site";

export const GET: APIRoute = ({ site }) => {
  const sitemap = new URL(sitemapPath, site);
  return new Response(`User-agent: *
Allow: /

Sitemap: ${sitemap.href}
`);
};
