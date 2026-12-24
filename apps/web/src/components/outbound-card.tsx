"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, type OutboundStatus } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";

/**
 * Turn uploaded contacts into one cold email campaign, saved as a draft.
 * Renders nothing while cold outbound is switched off (the API answers 404).
 */
export function OutboundCard({ siteId, contactCount }: { siteId: string; contactCount: number }) {
  const router = useRouter();
  const [status, setStatus] = useState<OutboundStatus | null>(null);
  const [source, setSource] = useState("");
  const [address, setAddress] = useState("");
  const [permitted, setPermitted] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let current = true;
    api
      .getOutboundStatus(siteId)
      .then((s) => {
        if (!current) return;
        setStatus(s);
        setAddress((a) => a || s.postal_address || "");
      })
      .catch(() => current && setStatus(null));
    return () => {
      current = false;
    };
  }, [siteId, contactCount]);

  if (!status || contactCount === 0) return null;

  async function draft(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const { segment_id } = await api.createOutboundAudience(siteId, {
        source: source.trim(),
        postal_address: address.trim(),
        confirm_permission: true,
      });
      const campaign = await api.createCampaignFromSegment(siteId, segment_id);
      router.push(`/dashboard/campaigns/${campaign.id}?site=${siteId}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Couldn't draft the email");
      setBusy(false);
    }
  }

  const { eligible, gmail_connected } = status;
  const ready = source.trim().length >= 3 && address.trim().length >= 10 && permitted;

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Email these contacts</CardTitle>
        <CardDescription>
          {eligible === 0
            ? "Everyone on your list has been emailed or has opted out."
            : `Beam drafts one email for the ${eligible} ${
                eligible === 1 ? "person" : "people"
              } you haven't emailed yet. You review it before anything is sent.`}
        </CardDescription>
      </CardHeader>
      {eligible > 0 && (
        <CardContent>
          <form onSubmit={draft} className="max-w-xl space-y-4">
            {!gmail_connected && (
              <p className="text-sm">
                You can draft now, but sending needs your own Gmail.{" "}
                <Link className="underline" href="/dashboard/connectors">
                  Connect Gmail
                </Link>
              </p>
            )}
            <div className="space-y-1.5">
              <Label htmlFor="outbound-source">Where did this list come from?</Label>
              <Input
                id="outbound-source"
                value={source}
                maxLength={300}
                placeholder="e.g. people I met at SaaS Meetup in November"
                onChange={(e) => setSource(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="outbound-address">Your postal address</Label>
              <p id="outbound-address-hint" className="text-xs text-muted-foreground">
                Shown at the bottom of each email.
              </p>
              <Input
                id="outbound-address"
                aria-describedby="outbound-address-hint"
                value={address}
                maxLength={300}
                onChange={(e) => setAddress(e.target.value)}
              />
            </div>
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-0.5"
                checked={permitted}
                onChange={(e) => setPermitted(e.target.checked)}
              />
              <span>I&apos;m allowed to email these people under the rules where they live.</span>
            </label>
            {error && (
              <p role="alert" className="text-sm text-destructive">
                {error}
              </p>
            )}
            <Button type="submit" disabled={!ready || busy}>
              {busy ? "Drafting..." : "Draft the email"}
            </Button>
          </form>
        </CardContent>
      )}
    </Card>
  );
}
