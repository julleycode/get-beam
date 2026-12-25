"use client";

import { useId } from "react";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

/** Labelled multi-line field shared by the profile and plan editors. */
export function TextField({
  label,
  hint,
  value,
  onChange,
  maxLength,
  rows = 2,
}: {
  label: string;
  hint?: string;
  value: string;
  onChange: (value: string) => void;
  maxLength?: number;
  rows?: number;
}) {
  const id = useId();
  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>{label}</Label>
      {hint && (
        <p id={`${id}-hint`} className="text-xs text-muted-foreground">
          {hint}
        </p>
      )}
      <Textarea
        id={id}
        aria-describedby={hint ? `${id}-hint` : undefined}
        rows={rows}
        maxLength={maxLength}
        className="min-h-0"
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

/** One item per line, trimmed, blanks dropped, capped to what the API accepts. */
export function toLines(text: string, maxItems: number, maxLength = 300): string[] {
  return text
    .split("\n")
    .map((line) => line.trim().slice(0, maxLength))
    .filter(Boolean)
    .slice(0, maxItems);
}
