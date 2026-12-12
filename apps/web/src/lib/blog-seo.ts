// Pure SEO helpers for public blog posts. Descriptions and titles come from
// fields the CMS already stored (meta, excerpt, or the post body). Nothing
// here invents claims.

export type BlogSeoFields = {
  slug: string;
  title: string;
  excerpt?: string | null;
  body_markdown?: string | null;
  meta_title?: string | null;
  meta_description?: string | null;
  canonical_url?: string | null;
  published_at?: string | null;
  updated_at?: string | null;
  created_at?: string | null;
  tags?: string[] | null;
};

const DESCRIPTION_MAX = 160;

/** Strip markdown to a single line. Used only when no excerpt or meta description exists. */
export function plainExcerpt(markdown: string, max = DESCRIPTION_MAX): string {
  const text = markdown
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/\[([^\]]+)\]\([^)]*\)/g, "$1")
    .replace(/^#{1,6}\s+/gm, "")
    .replace(/[*_>`]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
  if (!text) return "";
  if (text.length <= max) return text;
  return `${text.slice(0, max - 1).trimEnd()}…`;
}

export function blogPostTitle(post: Pick<BlogSeoFields, "title" | "meta_title">): string {
  const title = (post.meta_title || post.title).replace(/\s+/g, " ").trim();
  return title;
}

export function blogPostDescription(
  post: Pick<BlogSeoFields, "meta_description" | "excerpt" | "body_markdown">
): string | undefined {
  const fromField = (post.meta_description || post.excerpt || "").replace(/\s+/g, " ").trim();
  const text = fromField || plainExcerpt(post.body_markdown || "");
  return text || undefined;
}

/** Canonical is always this post's own URL. A CMS override is kept only when it already points here. */
export function blogPostCanonical(siteUrl: string, post: Pick<BlogSeoFields, "slug" | "canonical_url">): string {
  const self = `${siteUrl}/blog/${post.slug}`;
  const specified = post.canonical_url?.trim();
  if (!specified) return self;
  try {
    const given = new URL(specified);
    const own = new URL(self);
    const sameHost = given.host.toLowerCase() === own.host.toLowerCase();
    const samePath = given.pathname.replace(/\/$/, "") === own.pathname.replace(/\/$/, "");
    if (sameHost && samePath) return self;
  } catch {
    // Not a URL — fall through to the self URL.
  }
  return self;
}

/** Real post timestamp for sitemap lastmod and JSON-LD dateModified. Never "now". */
export function blogPostLastModified(
  post: Pick<BlogSeoFields, "updated_at" | "published_at" | "created_at">
): Date | undefined {
  const iso = post.updated_at || post.published_at || post.created_at;
  if (!iso) return undefined;
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? undefined : date;
}
