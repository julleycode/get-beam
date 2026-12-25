import type { Metadata } from "next";
import Link from "next/link";
import {
  OG_IMAGE,
  OG_IMAGE_HEIGHT,
  OG_IMAGE_WIDTH,
  REVALIDATE_SECONDS,
  fetchAllPublishedPosts,
  SITE_URL,
} from "@/lib/blog-fetch";
import { PostList } from "@/components/blog/post-list";

// See blog/page.tsx. The tag's post list is still cached on the fetch.
export const dynamic = "force-dynamic";

type Params = { params: Promise<{ tag: string }> };

function decodeTag(raw: string): string {
  return decodeURIComponent(raw);
}

export async function generateMetadata({ params }: Params): Promise<Metadata> {
  const tag = decodeTag((await params).tag);
  const title = `Posts tagged “${tag}”`;
  const description = `Beam blog articles about ${tag}: visitor identification, retargeting, and turning anonymous traffic into pipeline.`;
  const canonical = `${SITE_URL}/blog/tag/${encodeURIComponent(tag)}`;
  // `images` is spelled out because Next merges metadata shallowly — this
  // `openGraph` replaces the root layout's, so omitting it means no social card.
  return {
    title,
    description,
    alternates: { canonical },
    openGraph: {
      type: "website",
      siteName: "Beam",
      title,
      description,
      url: canonical,
      images: [{ url: OG_IMAGE, width: OG_IMAGE_WIDTH, height: OG_IMAGE_HEIGHT }],
    },
    twitter: {
      card: "summary_large_image",
      title,
      description,
      images: [OG_IMAGE],
    },
  };
}

export default async function BlogTagPage({ params }: Params) {
  const tag = decodeTag((await params).tag);
  const posts = await fetchAllPublishedPosts(tag, {
    revalidate: REVALIDATE_SECONDS,
  });

  return (
    <div>
      <Link href="/blog" className="text-sm text-muted-foreground hover:text-foreground">
        ← All posts
      </Link>
      <h1 className="mt-4 font-serif text-3xl font-semibold tracking-tight">
        Tagged <span className="text-[hsl(345,100%,45%)]">{tag}</span>
      </h1>
      <p className="mt-2 text-muted-foreground">
        {posts.length} {posts.length === 1 ? "post" : "posts"}
      </p>
      <PostList posts={posts} />
    </div>
  );
}
