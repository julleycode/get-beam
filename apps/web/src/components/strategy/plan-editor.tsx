"use client";

import Link from "next/link";
import { useState } from "react";
import type { GtmPlan, GtmPlay } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { TextField, toLines } from "./fields";

const CHANNELS: Record<GtmPlay["channel"], { label: string; href: string; action: string }> = {
  outbound: { label: "Outbound email", href: "/dashboard/contacts", action: "Upload your list" },
  inbound: { label: "Inbound", href: "/dashboard/visitors", action: "See your visitors" },
  agents: { label: "AI agents", href: "/dashboard/agent-gateway", action: "Set up your offers" },
};

const STATEMENTS = [
  ["target_buyer", "Target buyer"],
  ["positioning", "Positioning"],
  ["key_message", "Key message"],
] as const;

/** Edit the plan in place. Remount via `key` when a new plan is generated. */
export function PlanEditor({
  plan,
  siteId,
  saving,
  onSave,
}: {
  plan: GtmPlan;
  siteId: string;
  saving: boolean;
  onSave: (plan: GtmPlan) => void;
}) {
  const [draft, setDraft] = useState(plan);
  // Steps stay as raw text while typing so a trailing newline isn't swallowed.
  const [steps, setSteps] = useState(() => plan.plays.map((p) => p.steps.join("\n")));

  const setMessage = (index: number, message: string) =>
    setDraft((d) => ({
      ...d,
      plays: d.plays.map((p, i) => (i === index ? { ...p, message } : p)),
    }));

  const save = () =>
    onSave({
      ...draft,
      plays: draft.plays.map((p, i) => ({ ...p, steps: toLines(steps[i], 5) })),
    });

  return (
    <div className="space-y-6">
      <div className="grid gap-4 md:grid-cols-3">
        {STATEMENTS.map(([field, label]) => (
          <TextField
            key={field}
            label={label}
            value={draft[field]}
            onChange={(v) => setDraft((d) => ({ ...d, [field]: v }))}
            maxLength={600}
            rows={4}
          />
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        {draft.plays.map((play, i) => {
          const channel = CHANNELS[play.channel];
          return (
            <Card key={play.channel} className="flex flex-col">
              <CardHeader className="pb-3">
                <p className="text-xs text-muted-foreground">{channel.label}</p>
                <CardTitle className="text-base">{play.title}</CardTitle>
                {play.why && <p className="text-sm text-muted-foreground">{play.why}</p>}
              </CardHeader>
              <CardContent className="flex flex-1 flex-col gap-4">
                <TextField
                  label="What to say"
                  value={play.message}
                  onChange={(v) => setMessage(i, v)}
                  maxLength={600}
                  rows={4}
                />
                <TextField
                  label="Steps"
                  hint="One per line, up to 5"
                  value={steps[i]}
                  onChange={(v) => setSteps((s) => s.map((x, j) => (j === i ? v : x)))}
                  rows={6}
                />
                <Button asChild size="sm" variant="outline" className="mt-auto">
                  <Link href={`${channel.href}?site=${siteId}`}>{channel.action}</Link>
                </Button>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <Button size="sm" disabled={saving} onClick={save}>
        {saving ? "Saving..." : "Save plan"}
      </Button>
    </div>
  );
}
