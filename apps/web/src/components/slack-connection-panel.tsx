"use client";

import { useEffect, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MessageSquare, Unplug } from "lucide-react";
import { api, isNotFoundError } from "@/lib/api";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { StatusBadge } from "@/components/ui/status-badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

type Toast = { message: string; type: "success" | "error" };

const slackConnectionKey = (siteId: string) => ["slack-connection", siteId];

/**
 * Slack approvals: one workspace + channel per site. Beam posts AI drafts and
 * campaigns there with Approve / Reject / "Edit in Beam" buttons that only the
 * site owner's linked Slack account can use.
 *
 * Every /api/v1/slack route 404s while the backend flag is off, so a 404 on
 * the connection read renders nothing (no error, no dead card).
 */
export function SlackConnectionPanel({ siteId }: { siteId: string }) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const [toast, setToast] = useState<Toast | null>(null);
  const [confirmDisconnect, setConfirmDisconnect] = useState(false);
  const [connecting, setConnecting] = useState(false);
  const handledCallback = useRef(false);

  // OAuth round-trip result (?slack=connected|error): toast once, then strip
  // the param so a reload or back-nav doesn't replay it.
  useEffect(() => {
    const result = searchParams.get("slack");
    if (!result || handledCallback.current) return;
    handledCallback.current = true;
    if (result === "connected") {
      setToast({ message: "Slack connected.", type: "success" });
    } else if (result === "error") {
      setToast({
        message: "Couldn't connect Slack. Please try again.",
        type: "error",
      });
    }
    const params = new URLSearchParams(searchParams.toString());
    params.delete("slack");
    const qs = params.toString();
    router.replace(qs ? `${pathname}?${qs}` : pathname, { scroll: false });
  }, [searchParams, pathname, router]);

  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => setToast(null), 4000);
    return () => clearTimeout(timer);
  }, [toast]);

  const connectionQuery = useQuery({
    queryKey: slackConnectionKey(siteId),
    queryFn: () => api.getSlackConnection(siteId),
    enabled: !!siteId,
    // A 404 means the feature is off — retrying it is pointless.
    retry: (count, err) => !isNotFoundError(err) && count < 1,
  });

  const invalidate = () =>
    queryClient.invalidateQueries({ queryKey: slackConnectionKey(siteId) });

  const testMutation = useMutation({
    mutationFn: () => api.testSlackConnection(siteId),
    onSuccess: (r) =>
      setToast(
        r.ok
          ? { message: "Test message sent to Slack.", type: "success" }
          : {
              message: "Slack didn't accept the test message. Try reconnecting.",
              type: "error",
            }
      ),
    onError: (err) =>
      setToast({
        message: err instanceof Error ? err.message : "Test failed",
        type: "error",
      }),
    onSettled: invalidate,
  });

  const disconnectMutation = useMutation({
    mutationFn: () => api.disconnectSlack(siteId),
    onSuccess: () => {
      setConfirmDisconnect(false);
      setToast({ message: "Slack disconnected.", type: "success" });
    },
    onError: (err) =>
      setToast({
        message: err instanceof Error ? err.message : "Couldn't disconnect",
        type: "error",
      }),
    onSettled: invalidate,
  });

  async function handleConnect() {
    if (!siteId) return;
    setConnecting(true);
    try {
      const { authorize_url } = await api.connectSlack(siteId);
      window.location.assign(authorize_url); // hand off to Slack's consent screen
    } catch (err) {
      setToast({
        message:
          err instanceof Error ? err.message : "Couldn't start the Slack connection",
        type: "error",
      });
      setConnecting(false);
    }
  }

  const toastEl = toast && (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "fixed right-4 top-4 z-50 rounded-lg px-4 py-3 text-sm font-medium shadow-lg",
        toast.type === "success"
          ? "bg-success text-primary-foreground"
          : "bg-destructive text-destructive-foreground"
      )}
    >
      <div className="flex items-center gap-2">
        <span>{toast.message}</span>
        <button
          type="button"
          aria-label="Dismiss"
          onClick={() => setToast(null)}
          className="ml-2 opacity-80 hover:opacity-100"
        >
          x
        </button>
      </div>
    </div>
  );

  // Feature flag off (404) or no site yet: render nothing but a pending toast.
  if (!siteId || (connectionQuery.isError && isNotFoundError(connectionQuery.error))) {
    return toastEl || null;
  }

  const conn = connectionQuery.data;
  const busy = connecting || testMutation.isPending || disconnectMutation.isPending;

  let body: React.ReactNode;
  if (connectionQuery.isPending) {
    body = <p className="text-sm text-muted-foreground">Loading…</p>;
  } else if (connectionQuery.isError) {
    body = (
      <div className="space-y-3">
        <p className="text-sm text-destructive">
          {connectionQuery.error instanceof Error
            ? connectionQuery.error.message
            : "Couldn't load the Slack connection."}
        </p>
        <Button variant="outline" size="sm" onClick={() => connectionQuery.refetch()}>
          Retry
        </Button>
      </div>
    );
  } else if (conn?.status === "error") {
    body = (
      <div className="space-y-3">
        <p className="text-sm text-destructive">
          Beam can&apos;t reach your Slack workspace
          {conn.team_name ? ` (${conn.team_name})` : ""}. Reconnect to keep getting
          drafts in Slack.
        </p>
        <div className="flex items-center gap-2">
          <Button size="sm" disabled={busy} onClick={handleConnect}>
            {connecting ? "Redirecting…" : "Reconnect"}
          </Button>
          <IconButton
            label="Disconnect Slack"
            danger
            disabled={busy}
            onClick={() => setConfirmDisconnect(true)}
          >
            <Unplug className="h-4 w-4" />
          </IconButton>
        </div>
      </div>
    );
  } else if (conn?.connected) {
    body = (
      <div className="space-y-3">
        <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
          <dt className="text-muted-foreground">Workspace</dt>
          <dd className="font-medium">{conn.team_name || "Unknown workspace"}</dd>
          <dt className="text-muted-foreground">Channel</dt>
          <dd className="font-medium">
            {conn.channel_name ? `#${conn.channel_name.replace(/^#/, "")}` : "Not set"}
          </dd>
        </dl>
        {conn.owner_linked ? (
          <StatusBadge status="owner_linked" label="Owner linked" tone="success" />
        ) : (
          <StatusBadge
            status="owner_not_linked"
            label="Reconnect to link your Slack account"
            tone="warning"
            className="normal-case"
          />
        )}
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="outline"
            size="sm"
            disabled={busy}
            onClick={() => testMutation.mutate()}
          >
            {testMutation.isPending ? "Sending…" : "Send test message"}
          </Button>
          {!conn.owner_linked && (
            <Button size="sm" disabled={busy} onClick={handleConnect}>
              {connecting ? "Redirecting…" : "Reconnect"}
            </Button>
          )}
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => setConfirmDisconnect(true)}
          >
            Disconnect
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          Messages include visitor name, company, email and draft text.
        </p>
      </div>
    );
  } else {
    body = (
      <div className="space-y-3">
        <p className="text-sm text-muted-foreground">
          Get AI drafts and campaigns in Slack. Approve or reject with one click.
          Only you can approve.
        </p>
        <Button size="sm" disabled={busy} onClick={handleConnect}>
          {connecting ? "Redirecting…" : "Connect Slack"}
        </Button>
      </div>
    );
  }

  return (
    <>
      {toastEl}
      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="flex items-center gap-2 text-base">
              <MessageSquare className="h-4 w-4" aria-hidden="true" />
              Slack approvals
            </CardTitle>
            {conn && (
              <StatusBadge
                status={conn.status}
                tone={
                  conn.status === "connected"
                    ? "success"
                    : conn.status === "error"
                      ? "destructive"
                      : "neutral"
                }
              />
            )}
          </div>
          <CardDescription>
            Review AI drafts and email campaigns from a Slack channel. Edits open
            in Beam.
          </CardDescription>
        </CardHeader>
        <CardContent>{body}</CardContent>
      </Card>

      <Dialog
        open={confirmDisconnect}
        onOpenChange={(open) => !disconnectMutation.isPending && setConfirmDisconnect(open)}
      >
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Disconnect Slack?</DialogTitle>
            <DialogDescription>
              Beam will stop posting drafts and campaigns to
              {conn?.channel_name ? ` #${conn.channel_name.replace(/^#/, "")}` : " Slack"}
              . Buttons on messages already posted will stop working. You can still
              approve everything from the Beam dashboard.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="ghost"
              disabled={disconnectMutation.isPending}
              onClick={() => setConfirmDisconnect(false)}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              disabled={disconnectMutation.isPending}
              onClick={() => disconnectMutation.mutate()}
            >
              {disconnectMutation.isPending ? "Disconnecting…" : "Disconnect"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  );
}
