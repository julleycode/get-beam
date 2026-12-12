import { blogPostLastModified, type BlogSeoFields } from "@/lib/blog-seo";

export type SitemapChangeFrequency = "daily" | "weekly" | "monthly" | "yearly";

export type SitemapEntry = {
  url: string;
  lastModified?: Date;
  changeFrequency: SitemapChangeFrequency;
  priority: number;
};

// Public, indexable URLs. Auth, dashboard, API, and pages that already send
// noindex (onboarding, waitlisted) stay out.
const STATIC_PATHS: { path: string; changeFrequency: SitemapChangeFrequency; priority: number }[] = [
  { path: "/", changeFrequency: "weekly", priority: 1 },
  { path: "/pricing", changeFrequency: "monthly", priority: 0.8 },
  { path: "/blog", changeFrequency: "daily", priority: 0.9 },
  { path: "/beam/privacy.html", changeFrequency: "yearly", priority: 0.3 },
  { path: "/beam/terms.html", changeFrequency: "yearly", priority: 0.3 },
  { path: "/beam/letter.html", changeFrequency: "yearly", priority: 0.4 },
];

function absUrl(siteUrl: string, path: string): string {
  if (path === "/") return siteUrl;
  return `${siteUrl}${path}`;
}

export function buildSitemapEntries(siteUrl: string, posts: BlogSeoFields[]): SitemapEntry[] {
  const origin = siteUrl.replace(/\/$/, "");

  const staticRoutes: SitemapEntry[] = STATIC_PATHS.map((route) => ({
    url: absUrl(origin, route.path),
    changeFrequency: route.changeFrequency,
    priority: route.priority,
  }));

  const postRoutes: SitemapEntry[] = posts.map((post) => {
    const lastModified = blogPostLastModified(post);
    return {
      url: `${origin}/blog/${post.slug}`,
      ...(lastModified ? { lastModified } : {}),
      changeFrequency: "monthly" as const,
      priority: 0.7,
    };
  });

  const newestByTag = new Map<string, Date>();
  for (const post of posts) {
    const tags = post.tags ?? [];
    const modified = blogPostLastModified(post);
    if (!modified) continue;
    for (const tag of tags) {
      const prev = newestByTag.get(tag);
      if (!prev || modified > prev) newestByTag.set(tag, modified);
    }
  }
  const tagRoutes: SitemapEntry[] = Array.from(newestByTag.keys())
    .sort()
    .map((tag) => {
      const lastModified = newestByTag.get(tag);
      return {
        url: `${origin}/blog/tag/${encodeURIComponent(tag)}`,
        ...(lastModified ? { lastModified } : {}),
        changeFrequency: "weekly" as const,
        priority: 0.5,
      };
    });

  return [...staticRoutes, ...postRoutes, ...tagRoutes];
}

export function sitemapPath(url: string): string {
  return new URL(url).pathname;
}
