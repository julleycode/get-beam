import type { Metadata } from "next";
import {
  OG_IMAGE,
  OG_IMAGE_HEIGHT,
  OG_IMAGE_WIDTH,
  REVALIDATE_SECONDS,
  SITE_URL,
  fetchAllPublishedPosts,
} from "@/lib/blog-fetch";
import { PostList } from "@/components/blog/post-list";

// Request-time, not prerendered. The post list is cached for 5 minutes inside
// the fetch. Prerendering this page bakes "No posts yet" whenever the build
// cannot reach the API, and that HTML is what crawlers would get after deploy.
export const dynamic = "force-dynamic";

// The layout supplies the "| Beam" title template, so don't repeat the suffix.
const DESCRIPTION =
  "Guides on website visitor identification, retargeting, and turning anonymous traffic into pipeline.";

// `images` is spelled out here rather than inherited: Next merges metadata
// shallowly, so this `openGraph` REPLACES the root layout's — the bare
// `{ type: "website" }` this used to be left the page with no social card.
export const metadata: Metadata = {
  title: "Blog",
  description: DESCRIPTION,
  alternates: { canonical: `${SITE_URL}/blog` },
  openGraph: {
    type: "website",
    siteName: "Beam",
    title: "Beam Blog",
    description: DESCRIPTION,
    url: `${SITE_URL}/blog`,
    images: [{ url: OG_IMAGE, width: OG_IMAGE_WIDTH, height: OG_IMAGE_HEIGHT }],
  },
  twitter: {
    card: "summary_large_image",
    title: "Beam Blog",
    description: DESCRIPTION,
    images: [OG_IMAGE],
  },
};

export default async function BlogIndexPage() {
  // Every published post is linked from this index, including past the API's
  // 100-item page. A later page that is not linked from /blog stays
  // "Discovered - currently not indexed".
  const posts = await fetchAllPublishedPosts(undefined, {
    revalidate: REVALIDATE_SECONDS,
  });

  return (
    <div>
      <h1 className="font-serif text-4xl font-semibold tracking-tight">Blog</h1>
      <p className="mt-2 text-muted-foreground">
        Turning anonymous website traffic into pipeline.
      </p>
      <PostList posts={posts} />
    </div>
  );
}
