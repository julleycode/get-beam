import type { BlogPost, BlogPostListResponse } from "@/lib/api";

// Server-side fetchers for the PUBLIC blog. These hit P1's public endpoints
// (no auth). Distinct from the browser `api` singleton, which carries the
// user's bearer token and runs client-side.
//
// The list fetcher defaults to no-store (freshest possible list) but callers
// rendering a public page should opt into ISR via `{ revalidate }`. A single
// no-store fetch marks the WHOLE route dynamic, which silently overrides any
// `export const revalidate` on the page and makes every request a CDN MISS —
// slow TTFB for Googlebot and wasted crawl budget. Individual post pages keep
// the same short ISR window (they change rarely, and a brand-new slug renders
// on-demand anyway).

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

// Canonical public origin for canonical URLs, OG, sitemap.
export const SITE_URL = (
  process.env.NEXT_PUBLIC_SITE_URL || "https://getbeam.fyi"
).replace(/\/$/, "");

// Default social card for every App Router page that doesn't supply its own.
// The static marketing pages (public/beam/*.html) hard-code the same path.
export const OG_IMAGE = `${SITE_URL}/beam/social-share.png`;
export const OG_IMAGE_WIDTH = 1122;
export const OG_IMAGE_HEIGHT = 636;

export const REVALIDATE_SECONDS = 300;

// The public list endpoint rejects limit > 100 with HTTP 422. Callers that
// asked for 200 (sitemap, 2026-06-13) got an empty list because a non-OK
// response is treated as "no posts" — that wiped every URL except the three
// static ones. Never request more than this; page with offset instead.
export const BLOG_PAGE_SIZE = 100;

type FetchOpts = { revalidate?: number; offset?: number };

async function fetchPublishedPage(
  limit: number,
  tag: string | undefined,
  opts: FetchOpts | undefined
): Promise<{ posts: BlogPost[]; total: number }> {
  const pageSize = Math.min(Math.max(limit, 1), BLOG_PAGE_SIZE);
  try {
    const qs = new URLSearchParams({
      limit: String(pageSize),
      offset: String(opts?.offset ?? 0),
    });
    if (tag) qs.set("tag", tag);
    const res = await fetch(`${API_BASE}/api/v1/blog/posts?${qs.toString()}`, {
      // Opting in keeps the calling route statically renderable and shares the
      // Next data cache with /blog. `cache: "no-store"` bypasses that cache:
      // a single upstream failure then publishes an empty post list (the live
      // sitemap and llms.txt both did this while /blog still rendered posts).
      // The timeout stops a cold API from holding the function until the
      // platform kills it (a 5xx for the crawler).
      signal: AbortSignal.timeout(12_000),
      ...(opts?.revalidate !== undefined
        ? { next: { revalidate: opts.revalidate } }
        : { cache: "no-store" as const }),
    });
    if (!res.ok) return { posts: [], total: 0 };
    const data = (await res.json()) as BlogPostListResponse;
    return { posts: data.posts ?? [], total: data.total ?? data.posts?.length ?? 0 };
  } catch {
    // API unreachable (e.g. during a build with no backend) → empty list.
    return { posts: [], total: 0 };
  }
}

export async function fetchPublishedPosts(
  limit = 50,
  tag?: string,
  opts?: FetchOpts
): Promise<BlogPost[]> {
  const page = await fetchPublishedPage(limit, tag, opts);
  return page.posts;
}

/** Every published post, in pages of BLOG_PAGE_SIZE. Stops if a page comes back empty. */
export async function fetchAllPublishedPosts(
  tag?: string,
  opts?: { revalidate?: number }
): Promise<BlogPost[]> {
  const first = await fetchPublishedPage(BLOG_PAGE_SIZE, tag, { ...opts, offset: 0 });
  const posts = [...first.posts];
  if (posts.length === 0 || posts.length >= first.total) return posts;

  for (let offset = posts.length; offset < first.total; offset += BLOG_PAGE_SIZE) {
    const page = await fetchPublishedPage(BLOG_PAGE_SIZE, tag, { ...opts, offset });
    if (page.posts.length === 0) break;
    posts.push(...page.posts);
  }
  return posts;
}
export async function fetchPublishedPost(slug: string): Promise<BlogPost | null> {
  try {
    const res = await fetch(
      `${API_BASE}/api/v1/blog/posts/${encodeURIComponent(slug)}`,
      { next: { revalidate: REVALIDATE_SECONDS }, signal: AbortSignal.timeout(12_000) }
    );
    if (!res.ok) return null;
    return (await res.json()) as BlogPost;
  } catch {
    return null;
  }
}
