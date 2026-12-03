import { REVALIDATE_SECONDS, SITE_URL, fetchAllPublishedPosts } from "@/lib/blog-fetch";
import { blogPostDescription } from "@/lib/blog-seo";

// Serves /llms.txt (https://llmstxt.org/) — a curated, LLM-readable map of the
// public site. Same cached fetch as /blog. Not prerendered: a build during an
// API outage would otherwise publish this file with no posts.
export const dynamic = "force-dynamic";

// llms.txt link descriptions must be single-line. Collapse whitespace and cap
// length so a long excerpt can't blow up the file or break the list format.
function oneLine(text: string | null, max = 160): string {
  if (!text) return "";
  const clean = text.replace(/\s+/g, " ").trim();
  return clean.length > max ? `${clean.slice(0, max - 1).trimEnd()}…` : clean;
}

export async function GET(): Promise<Response> {
  let posts: Awaited<ReturnType<typeof fetchAllPublishedPosts>> = [];
  try {
    posts = await fetchAllPublishedPosts(undefined, { revalidate: REVALIDATE_SECONDS });
  } catch {
    // The pages section below is still useful if the post list can't be read.
  }

  const lines: string[] = [
    "# Beam",
    "",
    "> See who visits your site. Reach out on their turf.",
    "",
    "Beam is an AI agent that identifies anonymous website visitors, enriches their",
    "profiles (LinkedIn, Twitter, job and company info), and drafts retargeting",
    "outreach across email and social. Built for indie makers and DTC founders —",
    "Clay.com meets Retention.com, but simpler and cheaper. Anti-bot by design: the",
    "AI drafts, the human approves and sends. Beam never auto-sends.",
    "",
    "## Pages",
    "",
    `- [Home](${SITE_URL}/): What Beam is, how visitor identification and outreach drafting work.`,
    `- [Pricing](${SITE_URL}/pricing): Plans, quotas, and what each tier includes.`,
    `- [Blog](${SITE_URL}/blog): Guides on visitor identification, retargeting, and outreach.`,
  ];

  if (posts.length > 0) {
    lines.push("", "## Blog posts", "");
    for (const post of posts) {
      const desc = oneLine(blogPostDescription(post) || null);
      const suffix = desc ? `: ${desc}` : "";
      lines.push(`- [${post.title}](${SITE_URL}/blog/${post.slug})${suffix}`);
    }
  }

  lines.push("", "## Optional", "", `- [Sitemap](${SITE_URL}/sitemap.xml): Full list of indexable URLs.`, "");

  return new Response(lines.join("\n"), {
    headers: {
      "Content-Type": "text/plain; charset=utf-8",
      "Cache-Control": "public, max-age=0, s-maxage=3600, stale-while-revalidate=86400",
    },
  });
}
