import type { ReactNode } from "react";
import { ChevronDown, ExternalLink } from "lucide-react";
import { StatusBadge } from "@/components/ui/status-badge";
import type { VisitorDetail } from "@/lib/api-types";
import {
  emailStatusCopy,
  evidenceRows,
  reasonRows,
  SOURCES_DISAGREE,
  type EvidenceRow,
  type SourceLine,
} from "@/lib/enrichment-evidence";
import { cn } from "@/lib/utils";

const SUMMARY =
  "-mx-1 flex cursor-pointer list-none items-start justify-between gap-4 rounded-md px-1 transition-colors hover:bg-muted/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring [&::-webkit-details-marker]:hidden";

function Chevron() {
  return (
    <ChevronDown
      aria-hidden="true"
      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-muted-foreground transition-transform group-open/row:rotate-180"
    />
  );
}

/** One line of the profile. With `children` it opens, by mouse or keyboard. */
function Row({
  label,
  value,
  badge,
  open,
  children,
}: {
  label: string;
  value: ReactNode;
  badge?: ReactNode;
  open?: boolean;
  children?: ReactNode;
}) {
  const name = <span className="shrink-0 text-muted-foreground">{label}</span>;
  const shown = (
    <span className="min-w-0 text-right font-medium [overflow-wrap:anywhere]">
      {value}
      {badge ? <span className="mt-1 block">{badge}</span> : null}
    </span>
  );
  if (!children) {
    return (
      <div className="flex items-start justify-between gap-4 py-2 pr-5 text-sm">
        {name}
        {shown}
      </div>
    );
  }
  return (
    <details open={open} className="group/row py-2 text-sm">
      <summary className={SUMMARY}>
        {name}
        <span className="flex min-w-0 items-start gap-1.5">
          {shown}
          <Chevron />
        </span>
      </summary>
      <div className="mt-2 space-y-2 rounded-lg bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
        {children}
      </div>
    </details>
  );
}

function OutLink({ link }: { link: { href: string; text: string } }) {
  return (
    <a
      href={link.href}
      target="_blank"
      rel="noopener noreferrer nofollow"
      className="inline-flex max-w-full items-center gap-1 underline-offset-2 hover:text-primary hover:underline [overflow-wrap:anywhere]"
    >
      <ExternalLink aria-hidden="true" className="h-3 w-3 shrink-0" />
      {link.text}
    </a>
  );
}

function Source({ line }: { line: SourceLine }) {
  return (
    <li>
      {line.value !== null && (
        <p className="text-sm font-medium text-foreground [overflow-wrap:anywhere]">
          {line.value}
          {line.shown && (
            <span className="ml-1.5 text-xs font-normal text-muted-foreground">(shown above)</span>
          )}
        </p>
      )}
      <p>{line.origin}</p>
      {line.note && <p>{line.note}</p>}
      {line.link && <OutLink link={line.link} />}
    </li>
  );
}

function FieldRow({ row }: { row: EvidenceRow }) {
  return (
    <Row
      label={row.label}
      value={row.value}
      open={row.conflict}
      badge={
        row.conflict ? (
          <StatusBadge
            status="conflict"
            label={SOURCES_DISAGREE}
            tone="warning"
            className="normal-case"
          />
        ) : null
      }
    >
      {row.sources && (
        <>
          <ul className="space-y-2">
            {row.sources.map((line, i) => (
              <Source key={i} line={line} />
            ))}
          </ul>
          {row.link && <OutLink link={row.link} />}
        </>
      )}
    </Row>
  );
}

function EmailRow({ visitor }: { visitor: VisitorDetail }) {
  if (!visitor.email || !visitor.email_verification) return null;
  const copy = emailStatusCopy(visitor.email_verification);
  return (
    <Row
      label="Email"
      value={visitor.email}
      badge={
        <StatusBadge
          status={visitor.email_verification.status}
          label={copy.label}
          tone={copy.tone}
          className="normal-case"
        />
      }
    >
      <p>{copy.detail}</p>
      {copy.checked && <p>{copy.checked}</p>}
    </Row>
  );
}

/** The profile's values. Each opens to show where it came from and when. */
export function EnrichmentEvidence({ visitor }: { visitor: VisitorDetail }) {
  const { person, company } = evidenceRows(visitor);
  const opens = [...person, ...company].some((row) => row.sources);
  return (
    <>
      {opens && (
        <p className="pb-1 text-xs text-muted-foreground">
          Select a value to see where it came from.
        </p>
      )}
      <div className="divide-y divide-border/40">
        <EmailRow visitor={visitor} />
        {/* A number the person gave. Provider numbers have their own row. */}
        {visitor.phone && <Row label="Phone" value={visitor.phone} />}
        {person.map((row) => (
          <FieldRow key={row.field} row={row} />
        ))}
        {visitor.twitter_bio && <Row label="Twitter bio" value={visitor.twitter_bio} />}
        {company.map((row) => (
          <FieldRow key={row.field} row={row} />
        ))}
      </div>
    </>
  );
}

/** Why to write now. Each reason opens to show what it rests on. */
export function ReachOutReasons({
  reasons,
  className,
}: {
  reasons: VisitorDetail["reach_out_reasons"];
  className?: string;
}) {
  const rows = reasonRows(reasons);
  if (rows.length === 0) return null;
  return (
    <div className={cn("divide-y divide-primary/10", className)}>
      {rows.map((reason) => (
        <details key={reason.code} className="group/row py-1.5 text-sm">
          <summary className={SUMMARY}>
            <span className="min-w-0 [overflow-wrap:anywhere]">{reason.label}</span>
            <Chevron />
          </summary>
          <ul className="mt-1.5 space-y-1.5 text-xs text-muted-foreground">
            {reason.evidence.map((item, i) => (
              <li key={i} className="[overflow-wrap:anywhere]">
                {item.label}: <span className="font-medium text-foreground">{item.value}</span>
                <span className="block">{item.origin}</span>
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}
