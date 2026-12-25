"use client";

import { useState } from "react";
import { ChevronDown, History } from "lucide-react";
import { Button } from "@/components/ui/button";
import { api } from "@/lib/api";
import type { EarlierDetails as Earlier, VisitorDetail } from "@/lib/api-types";
import { earlierRows, formatDay } from "@/lib/enrichment-evidence";

function Entry({
  entry,
  onKeep,
  busy,
}: {
  entry: Earlier;
  onKeep: (id: string) => void;
  busy: boolean;
}) {
  const who = [entry.full_name, entry.email].filter(Boolean).join(" · ") || "Identity not recorded";
  const rows = earlierRows(entry);
  const formerEmployer = entry.reason === "job_change";
  return (
    <li className="space-y-2 py-3 first:pt-0 last:pb-0">
      <div>
        <p className="text-sm font-medium [overflow-wrap:anywhere]">{who}</p>
        <p className="text-xs text-muted-foreground">
          {formerEmployer ? "About their former employer, until " : "Recorded until "}
          {formatDay(entry.recorded_until)}
          {entry.kept_at && ` · Kept ${formatDay(entry.kept_at)}`}
        </p>
      </div>
      {rows.length > 0 ? (
        <dl className="space-y-1.5 text-xs">
          {rows.map((row) => (
            <div key={row.field} className="flex items-start justify-between gap-4">
              <dt className="shrink-0 text-muted-foreground">{row.label}</dt>
              <dd className="min-w-0 text-right [overflow-wrap:anywhere]">
                {row.value}
                <span className="block text-muted-foreground">{row.origin}</span>
              </dd>
            </div>
          ))}
        </dl>
      ) : (
        <p className="text-xs text-muted-foreground">Nothing else was recorded.</p>
      )}
      {!formerEmployer && !entry.kept_at && (
        <Button size="sm" variant="outline" disabled={busy} onClick={() => onKeep(entry.id)}>
          Same person, keep these
        </Button>
      )}
    </li>
  );
}

/** What was recorded for somebody this visitor is no longer taken for. Closed by
 * default, and never sent to viewers. */
export function EarlierDetails({
  siteId,
  visitor,
  onChanged,
}: {
  siteId: string;
  visitor: VisitorDetail;
  onChanged: (visitor: VisitorDetail) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  const entries = visitor.earlier_details ?? [];
  if (entries.length === 0) return null;

  const keep = async (id: string) => {
    setBusy(true);
    setError(false);
    try {
      await api.keepEarlierDetails(siteId, visitor.visitor_id, id);
      onChanged(await api.getVisitor(siteId, visitor.visitor_id));
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };

  return (
    <details className="group/earlier rounded-xl border bg-card px-5 py-3">
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-md text-sm font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden">
        <History aria-hidden="true" className="h-4 w-4 text-muted-foreground" />
        Earlier details
        <span className="font-normal text-muted-foreground">({entries.length})</span>
        <ChevronDown
          aria-hidden="true"
          className="ml-auto h-4 w-4 text-muted-foreground transition-transform group-open/earlier:rotate-180"
        />
      </summary>
      <p className="mt-2 text-xs text-muted-foreground">
        Recorded for a previous identity of this visitor. Beam does not use these unless you keep
        them.
      </p>
      <ul className="mt-3 divide-y divide-border/40">
        {entries.map((entry) => (
          <Entry key={entry.id} entry={entry} onKeep={keep} busy={busy} />
        ))}
      </ul>
      {error && (
        <p role="alert" className="mt-2 text-xs text-destructive">
          Could not keep these details. Try again.
        </p>
      )}
    </details>
  );
}
