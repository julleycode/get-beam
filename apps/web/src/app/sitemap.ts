import type { MetadataRoute } from "next";
import { REVALIDATE_SECONDS, SITE_URL, fetchAllPublishedPosts } from "@/lib/blog-fetch";
import { buildSitemapEntries } from "@/lib/sitemap-entries";

// Not prerendered. A build while the API is down would otherwise freeze a
// sitemap that has no posts. The fetch itself is cached for REVALIDATE_SECONDS
// and shares /blog's cache entry.
export const dynamic = "force-dynamic";

export default async function sitemap(): Promise<MetadataRoute.Sitemap> {
  let posts: Awaited<ReturnType<typeof fetchAllPublishedPosts>> = [];
  try {
    posts = await fetchAllPublishedPosts(undefined, { revalidate: REVALIDATE_SECONDS });
  } catch {
    // Keep the static URLs in the file. A thrown error here would 500 the
    // sitemap, which drops it from Search Console.
  }
  return buildSitemapEntries(SITE_URL, posts);
}
