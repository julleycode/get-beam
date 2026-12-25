"use client";

import { useState } from "react";
import type { SiteProfile } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { TextField, toLines } from "./fields";

const MAX_ITEMS = 8;
const MAX_PERSONAS = 3;
const MAX_COMPETITORS = 5;

// "Role: pain" and "Name: how they differ" keep pairs editable as plain lines.
const joinPair = (left: string, right: string) => (right ? `${left}: ${right}` : left);
function splitPair(line: string): [string, string] {
  const at = line.indexOf(":");
  const [left, right] = at === -1 ? [line, ""] : [line.slice(0, at), line.slice(at + 1)];
  return [left.trim().slice(0, 300), right.trim().slice(0, 300)];
}

/** Review and correct what Beam learned from the site. Remount via `key` for a new profile. */
export function ProfileEditor({
  profile,
  needsReview,
  saving,
  onSave,
}: {
  profile: SiteProfile;
  needsReview: boolean;
  saving: boolean;
  onSave: (profile: SiteProfile) => void;
}) {
  const { personas, firmographics } = profile.icp;
  const [summary, setSummary] = useState(profile.summary);
  const [sells, setSells] = useState(profile.sells.join("\n"));
  const [buyers, setBuyers] = useState(personas.map((p) => joinPair(p.role, p.pain)).join("\n"));
  const [industries, setIndustries] = useState(firmographics.industries.join("\n"));
  const [competitors, setCompetitors] = useState(
    profile.competitors.map((c) => joinPair(c.name, c.how)).join("\n"),
  );

  function save() {
    const domains = new Map(profile.competitors.map((c) => [c.name, c.domain]));
    onSave({
      ...profile,
      summary: summary.trim(),
      sells: toLines(sells, MAX_ITEMS),
      icp: {
        personas: toLines(buyers, MAX_PERSONAS, 700).map((line) => {
          const [role, pain] = splitPair(line);
          return { role, pain };
        }),
        firmographics: { ...firmographics, industries: toLines(industries, MAX_ITEMS) },
      },
      competitors: toLines(competitors, MAX_COMPETITORS, 700).map((line) => {
        const [name, how] = splitPair(line);
        return { name, how, domain: domains.get(name) ?? null };
      }),
    });
  }

  return (
    <div className="space-y-4">
      <TextField label="What you do" value={summary} onChange={setSummary} maxLength={1000} rows={3} />
      <div className="grid gap-4 md:grid-cols-2">
        <TextField label="What you sell" hint="One per line" value={sells} onChange={setSells} rows={4} />
        <TextField
          label="Who buys"
          hint="One per line, up to 3. Role: their problem"
          value={buyers}
          onChange={setBuyers}
          rows={4}
        />
        <TextField label="Industries" hint="One per line" value={industries} onChange={setIndustries} rows={3} />
        <TextField
          label="Competitors"
          hint="One per line, up to 5. Name: how they differ"
          value={competitors}
          onChange={setCompetitors}
          rows={3}
        />
      </div>
      <Button size="sm" onClick={save} disabled={saving || !summary.trim()}>
        {saving ? "Saving..." : needsReview ? "Looks right, save" : "Save changes"}
      </Button>
    </div>
  );
}
