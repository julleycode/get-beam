import type { MetadataRoute } from "next";
import { REVALIDATE_SECONDS, SITE_URL, fetchAllPublishedPosts } from "@/lib/blog-fetch";
import { buildSitemapEntries } from "@/lib/sitemap-entries";

// Same ISR window as /blog. A no-store fetch here used to miss the data cache
// that /blog reads, so one upstream failure (HTTP 422 when limit was 200, or a
// later non-200 from the API) published a sitemap of only the three static URLs.
export const revalidate = 300;

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  const posts = await fetchAllPublishedPosts(undefined, { revalidate: REVALIDATE_SECONDS });
  return buildSitemapEntries(SITE_URL, posts);
}
