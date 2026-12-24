/** One JSON line per event. Pass names and numbers only, never binding values. */
export function log(
  level: "info" | "error",
  event: string,
  fields: Record<string, unknown> = {},
): void {
  console[level](JSON.stringify({ event, ...fields }));
}
