import { describe, expect, it } from "vitest";
import {
  blogPostCanonical,
  blogPostDescription,
  blogPostLastModified,
  blogPostTitle,
} from "./blog-seo";

const SITE = "https://getbeam.fyi";

describe("blog post SEO helpers", () => {
  it("uses the stored meta description, then the excerpt, then the body", () => {
    expect(
      blogPostDescription({
        meta_description: "Stored description.",
        excerpt: "Excerpt.",
        body_markdown: "Body text.",
      })
    ).toBe("Stored description.");
    expect(
      blogPostDescription({ meta_description: null, excerpt: "Excerpt only.", body_markdown: "Body." })
    ).toBe("Excerpt only.");
    expect(
      blogPostDescription({
        meta_description: "  ",
        excerpt: null,
        body_markdown: "## Hello\n\nA [link](https://example.com) in the body.",
      })
    ).toBe("Hello A link in the body.");
  });

  it("keeps the existing title and does not invent one", () => {
    expect(blogPostTitle({ title: "Real title", meta_title: null })).toBe("Real title");
    expect(blogPostTitle({ title: "Real title", meta_title: "Meta title" })).toBe("Meta title");
  });

  it("emits a self-referencing canonical", () => {
    expect(blogPostCanonical(SITE, { slug: "first-10-customers", canonical_url: null })).toBe(
      `${SITE}/blog/first-10-customers`
    );
    expect(
      blogPostCanonical(SITE, {
        slug: "first-10-customers",
        canonical_url: `${SITE}/blog/first-10-customers/`,
      })
    ).toBe(`${SITE}/blog/first-10-customers`);
    expect(
      blogPostCanonical(SITE, {
        slug: "first-10-customers",
        canonical_url: "https://other.example/post",
      })
    ).toBe(`${SITE}/blog/first-10-customers`);
  });

  it("uses the post's updated or published date, never the current time", () => {
    const updated = blogPostLastModified({
      updated_at: "2026-08-01T00:00:00.000Z",
      published_at: "2026-07-01T00:00:00.000Z",
      created_at: "2026-06-01T00:00:00.000Z",
    });
    expect(updated?.toISOString()).toBe("2026-08-01T00:00:00.000Z");
    const published = blogPostLastModified({
      published_at: "2026-07-01T00:00:00.000Z",
      created_at: "2026-06-01T00:00:00.000Z",
    });
    expect(published?.toISOString()).toBe("2026-07-01T00:00:00.000Z");
  });
});
