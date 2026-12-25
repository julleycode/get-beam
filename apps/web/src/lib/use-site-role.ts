"use client";

import { useQuery } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { TeamRole } from "@/lib/api-types";

/**
 * The current user's role on `siteId`, read off the sites list they already
 * load anywhere a SiteSelector is mounted (shared react-query cache, so this
 * adds no request in practice).
 *
 * Absent role = "owner" — older backends and constructions that don't set it.
 * This is ADVISORY: it exists to hide write CTAs a viewer can't use, never to
 * grant anything. The backend is the enforcement point (404 on denial).
 */
export function useSiteRole(siteId: string): TeamRole {
  const { data } = useQuery({
    queryKey: ["sites"],
    queryFn: () => api.listSites(),
    staleTime: 60_000,
    enabled: !!siteId,
  });
  return data?.find((s) => s.site_id === siteId)?.role ?? "owner";
}

/** Convenience: viewers see the app read-only. */
export function useIsViewer(siteId: string): boolean {
  return useSiteRole(siteId) === "viewer";
}
