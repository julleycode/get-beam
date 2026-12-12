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

// `next build` has no data cache and, right now, cannot reach the API
// (Railway "Application not found"). Swallowing that into an empty list and
// prerendering it would publish a blog with no posts. At runtime a failed
// revalidate fetch must throw so Next keeps the previous cached 200 — a
// non-200 is not written into the fetch cache (Next only stores status 200).
function emptyOnFailure(): boolean {
  return process.env.NEXT_PHASE === "phase-production-build";
}

async function fetchPublishedPage(
  limit: number,
  tag: string | undefined,
  opts: FetchOpts | undefined
): Promise<{ posts: BlogPost[]; total: number }> {
  const pageSize = Math.min(Math.max(limit, 1), BLOG_PAGE_SIZE);
  // Omit offset=0. The live /blog cache key is `?limit=100` with no offset.
  // Adding `&offset=0` would miss that entry and, on an API miss, look like
  // the blog had no posts.
  const qs = new URLSearchParams({ limit: String(pageSize) });
  if (opts?.offset) qs.set("offset", String(opts.offset));
  if (tag) qs.set("tag", tag);
  try {
    const res = await fetch(`${API_BASE}/api/v1/blog/posts?${qs.toString()}`, {
      // `revalidate` shares the Next data cache with /blog. `no-store` does
      // not: one upstream failure then publishes an empty post list (what
      // /sitemap.xml and /llms.txt were doing). 12s cap so a cold API cannot
      // hold the function until the platform turns it into a 5xx.
      signal: AbortSignal.timeout(12_000),
      ...(opts?.revalidate !== undefined
        ? { next: { revalidate: opts.revalidate } }
        : { cache: "no-store" as const }),
    });
    if (!res.ok) {
      if (emptyOnFailure() || opts?.revalidate === undefined) return { posts: [], total: 0 };
      throw new Error(`blog list ${res.status}`);
    }
    const data = (await res.json()) as BlogPostListResponse;
    return { posts: data.posts ?? [], total: data.total ?? data.posts?.length ?? 0 };
  } catch (err) {
    if (emptyOnFailure() || opts?.revalidate === undefined) return { posts: [], total: 0 };
    throw err;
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
    if (res.ok) return (await res.json()) as BlogPost;
    const body = await res.text();
    // FastAPI's own 404. A Railway "Application not found" is also HTTP 404
    // and must not be cached as "this post does not exist".
    if (res.status === 404 && body.includes("Post not found")) return null;
    if (emptyOnFailure()) return null;
    throw new Error(`blog post ${res.status}`);
  } catch (err) {
    if (emptyOnFailure()) return null;
    throw err;
  }
}
