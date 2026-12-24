"use client";

import { Fragment, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, Site } from "@/lib/api";
import type { PlaybookTrackRecord } from "@/lib/api-types";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { formatPositiveRate } from "@/lib/engage-track-record";

/**
 * How each reply approach has performed, per site. Hidden while outcome
 * measurement is off, because every figure would read as zero.
 */
export function EngageTrackRecord({ sites }: { sites: Site[] }) {
  const [selected, setSelected] = useState<string | null>(null);
  // Falls back to the first site if the selected one was just deleted.
  const siteId =
    sites.find((s) => s.site_id === selected)?.site_id ?? sites[0]?.site_id;

  const { data } = useQuery({
    queryKey: ["engage-track-record", siteId],
    queryFn: () => api.getEngageTrackRecord(siteId),
    enabled: !!siteId,
  });

  if (!data?.capture_enabled) return null;

  return (
    <Card>
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-sm font-medium">
            What&apos;s working in your replies
          </CardTitle>
          {sites.length > 1 && (
            <select
              aria-label="Site"
              className="rounded-md border bg-background px-2 py-1 text-xs"
              value={siteId}
              onChange={(e) => setSelected(e.target.value)}
            >
              {sites.map((s) => (
                <option key={s.site_id} value={s.site_id}>
                  {s.name}
                </option>
              ))}
            </select>
          )}
        </div>
        <CardDescription className="text-xs">
          Of the people you replied to, how many led to a reply back or a site
          visit
        </CardDescription>
      </CardHeader>
      <CardContent>
        {data.playbooks.length === 0 ? (
          <p className="text-xs text-muted-foreground">
            No sent replies measured yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-muted-foreground">
                  <th className="hidden py-1 pr-4 font-medium sm:table-cell">
                    Approach
                  </th>
                  <th className="py-1 pr-2 sm:pr-4 text-right font-medium">Sent</th>
                  <th className="py-1 pr-2 sm:pr-4 text-right font-medium">Replies back</th>
                  <th className="py-1 text-right font-medium">Positive rate</th>
                </tr>
              </thead>
              <tbody>
                {data.playbooks.map((p) => (
                  <Fragment key={p.strategy}>
                    {/* On a phone the name gets its own row, so the numbers fit. */}
                    <tr className="border-t sm:hidden">
                      <td colSpan={3} className="pt-2">
                        {p.label}
                      </td>
                    </tr>
                    <tr className="align-top sm:border-t">
                      <td className="hidden py-2 pr-4 sm:table-cell">{p.label}</td>
                      <td className="py-2 pr-2 text-right font-mono tabular-nums sm:pr-4">
                        {p.sends}
                      </td>
                      <td className="py-2 pr-2 text-right font-mono tabular-nums sm:pr-4">
                        {p.replies_back}
                      </td>
                      <td className="py-2 text-right">
                        <PositiveRate
                          playbook={p}
                          minSampleSize={data.min_sample_size}
                        />
                      </td>
                    </tr>
                  </Fragment>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

/** Two short lines on a phone, one line from `sm` up. */
function PositiveRate({
  playbook,
  minSampleSize,
}: {
  playbook: PlaybookTrackRecord;
  minSampleSize: number;
}) {
  const result = formatPositiveRate(playbook, minSampleSize);
  if (!result) {
    return (
      <span className="text-xs text-muted-foreground">Not enough data</span>
    );
  }
  return (
    <>
      <span className="block font-mono tabular-nums sm:inline">
        {result.rate}
      </span>{" "}
      <span className="block whitespace-nowrap text-xs text-muted-foreground sm:inline">
        {result.sample}
      </span>
    </>
  );
}
