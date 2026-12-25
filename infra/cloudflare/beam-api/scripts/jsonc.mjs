/** Parse JSON with comments and trailing commas, as wrangler.jsonc allows. */
export function parseJsonc(text) {
  // Strings are matched first, so "https://..." and ", ]" inside them are kept.
  const withoutComments = text.replace(
    /("(?:\\.|[^"\\])*")|\/\/[^\n]*|\/\*[\s\S]*?\*\//g,
    (_match, string) => string ?? "",
  );
  return JSON.parse(
    withoutComments.replace(
      /("(?:\\.|[^"\\])*")|,(?=\s*[}\]])/g,
      (_match, string) => string ?? "",
    ),
  );
}
