import fs from "node:fs";
import path from "node:path";
import { describe, expect, it, vi, afterEach } from "vitest";
import { fetchAllPublishedPosts, fetchPublishedPosts } from "./blog-fetch";
import { buildSitemapEntries, sitemapPath } from "./sitemap-entries";

const WEB_ROOT = path.resolve(__dirname, "../..");

function routeFile(pathname: string): string | null {
  if (pathname === "/") return "public/beam/index.html";
  if (pathname.startsWith("/beam/") && pathname.endsWith(".html")) return `public${pathname}`;
  if (pathname === "/pricing") return "src/app/pricing/page.tsx";
  if (pathname === "/blog") return "src/app/blog/page.tsx";
  if (pathname.startsWith("/blog/tag/")) return "src/app/blog/tag/[tag]/page.tsx";
  if (pathname.startsWith("/blog/")) return "src/app/blog/[slug]/page.tsx";
  return null;
}

describe("sitemap entries", () => {
  const posts = [
    {
      slug: "clearbit-reveal-alternative",
      title: "Clearbit Reveal Alternative",
      published_at: "2026-07-01T00:00:00.000Z",
      updated_at: "2026-08-02T00:00:00.000Z",
      created_at: "2026-06-01T00:00:00.000Z",
      tags: ["visitor-identification"],
    },
    {
      slug: "first-10-customers",
      title: "How to Get Your First 10 Customers",
      published_at: "2026-07-15T00:00:00.000Z",
      created_at: "2026-07-10T00:00:00.000Z",
      tags: ["sales"],
    },
  ];

  it("lists public pages and posts, with lastmod from the post not from now", () => {
    const before = Date.now();
    const entries = buildSitemapEntries("https://getbeam.fyi", posts);
    const urls = entries.map((entry) => entry.url);
    expect(urls).toEqual([
      "https://getbeam.fyi",
      "https://getbeam.fyi/pricing",
      "https://getbeam.fyi/blog",
      "https://getbeam.fyi/beam/privacy.html",
      "https://getbeam.fyi/beam/terms.html",
      "https://getbeam.fyi/beam/letter.html",
      "https://getbeam.fyi/blog/clearbit-reveal-alternative",
      "https://getbeam.fyi/blog/first-10-customers",
      "https://getbeam.fyi/blog/tag/sales",
      "https://getbeam.fyi/blog/tag/visitor-identification",
    ]);
    const post = entries.find((entry) => entry.url.endsWith("/blog/clearbit-reveal-alternative"));
    expect(post?.lastModified?.toISOString()).toBe("2026-08-02T00:00:00.000Z");
    expect(post!.lastModified!.getTime()).toBeLessThan(before);
    expect(urls.some((url) => url.includes("/dashboard") || url.includes("/api") || url.includes("/sign-in"))).toBe(
      false
    );
    expect(urls.some((url) => url.includes("/onboarding") || url.includes("waitlisted"))).toBe(false);

    for (const entry of entries) {
      const file = routeFile(sitemapPath(entry.url));
      expect(file, entry.url).toBeTruthy();
      expect(fs.existsSync(path.join(WEB_ROOT, file!)), file ?? undefined).toBe(true);
    }

    console.log(
      `sitemap check: ${entries.length} urls, each path maps to a real route (${entries.map((e) => sitemapPath(e.url)).join(", ")})`
    );
  });
});

describe("blog list pagination", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("never asks the API for limit over 100 and follows offset until total", async () => {
    const urls: string[] = [];
    const all = Array.from({ length: 120 }, (_, i) => ({
      slug: `post-${i}`,
      title: `Post ${i}`,
      published_at: "2026-01-01T00:00:00.000Z",
      created_at: "2026-01-01T00:00:00.000Z",
    }));
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: string) => {
        urls.push(String(input));
        const url = new URL(String(input));
        const limit = Number(url.searchParams.get("limit"));
        const offset = Number(url.searchParams.get("offset") || "0");
        expect(limit).toBeLessThanOrEqual(100);
        return new Response(JSON.stringify({ posts: all.slice(offset, offset + limit), total: all.length }), {
          status: 200,
        });
      })
    );

    const posts = await fetchAllPublishedPosts(undefined, { revalidate: 300 });
    expect(posts).toHaveLength(120);
    expect(urls).toHaveLength(2);
    expect(new URL(urls[0]).searchParams.get("limit")).toBe("100");
    expect(new URL(urls[1]).searchParams.get("offset")).toBe("100");

    urls.length = 0;
    await fetchPublishedPosts(200);
    expect(new URL(urls[0]).searchParams.get("limit")).toBe("100");
  });
});

describe("next.config host redirects", () => {
  it("permanently redirects www and http to https://getbeam.fyi", () => {
    const src = fs.readFileSync(path.join(WEB_ROOT, "next.config.mjs"), "utf8");
    expect(src).toContain('value: "www.getbeam.fyi"');
    expect(src).toContain('key: "x-forwarded-proto", value: "http"');
    expect(src).toContain('destination: "https://getbeam.fyi/:path*"');
    expect(src).toContain("permanent: true");
  });
});
