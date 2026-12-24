"use client";

import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "@/lib/api";
import type { TeamMemberEntry, TeamMembership } from "@/lib/api-types";
import { PageHeader } from "@/components/page-header";
import { UpgradeModal } from "@/components/upgrade-modal";
import { ErrorBanner } from "@/components/error-banner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { StatusBadge } from "@/components/ui/status-badge";
import { Skeleton } from "@/components/ui/skeleton";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";

type InviteRole = "member" | "viewer";

// Structured 402 detail (`team_seats_unavailable` / `team_seat_limit_reached`)
// is attached to the thrown Error by the API client — same shape as
// `site_limit_reached`, which is why the upgrade modal can reuse it verbatim.
function seatErrorCode(err: unknown): string | null {
  const detail = (err as { detail?: { code?: string } } | undefined)?.detail;
  const code = detail?.code;
  return code === "team_seats_unavailable" || code === "team_seat_limit_reached"
    ? code
    : null;
}

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

export default function TeamPage() {
  const queryClient = useQueryClient();

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["team"],
    queryFn: () => api.getTeam(),
    staleTime: 60_000,
  });

  const invalidateTeam = () =>
    queryClient.invalidateQueries({ queryKey: ["team"] });

  const [email, setEmail] = useState("");
  const [role, setRole] = useState<InviteRole>("member");
  const [upgradeReason, setUpgradeReason] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const inviteMut = useMutation({
    mutationFn: () => api.inviteTeamMember(email.trim().toLowerCase(), role),
    onSuccess: (invite) => {
      setEmail("");
      setActionError(
        invite.email_sent
          ? null
          : "Invite created, but we couldn't send the email. Copy the link below and share it yourself."
      );
      invalidateTeam();
    },
    onError: (err) => {
      const code = seatErrorCode(err);
      if (code) {
        setUpgradeReason(
          code === "team_seats_unavailable"
            ? "Team seats are included in Max. Upgrade to share your workspace."
            : "Every team seat is in use. Upgrade for more, or revoke a seat first."
        );
        return;
      }
      setActionError(errorMessage(err, "Couldn't send that invite."));
    },
  });

  const roleMut = useMutation({
    mutationFn: (vars: { id: string; role: InviteRole }) =>
      api.updateTeamMemberRole(vars.id, vars.role),
    onSuccess: () => {
      setActionError(null);
      invalidateTeam();
    },
    onError: (err) =>
      setActionError(errorMessage(err, "Couldn't change that role.")),
  });

  const revokeMut = useMutation({
    mutationFn: (id: string) => api.revokeTeamMember(id),
    onSuccess: () => {
      setActionError(null);
      invalidateTeam();
    },
    onError: (err) =>
      setActionError(errorMessage(err, "Couldn't remove that person.")),
  });

  const leaveMut = useMutation({
    mutationFn: (id: string) => api.leaveTeam(id),
    onSuccess: () => {
      setActionError(null);
      invalidateTeam();
    },
    onError: (err) =>
      setActionError(errorMessage(err, "Couldn't leave that workspace.")),
  });

  async function copyAcceptUrl(member: TeamMemberEntry) {
    if (!member.accept_url) return;
    try {
      await navigator.clipboard.writeText(member.accept_url);
      setCopiedId(member.id);
      setTimeout(() => setCopiedId(null), 2000);
    } catch {
      // clipboard unavailable (insecure origin / permission denied) — no-op
    }
  }

  function handleRevoke(member: TeamMemberEntry) {
    const what =
      member.status === "pending"
        ? `Revoke the invite for ${member.email}?`
        : `Remove ${member.email}? They lose access to all of your sites immediately.`;
    if (!window.confirm(what)) return;
    revokeMut.mutate(member.id);
  }

  function handleLeave(membership: TeamMembership) {
    if (
      !window.confirm(
        `Leave ${membership.owner_name}'s workspace? You lose access to their sites immediately.`
      )
    )
      return;
    leaveMut.mutate(membership.id);
  }

  if (isLoading) {
    return (
      <div>
        <PageHeader title="Team" />
        <Skeleton className="h-40 w-full" />
      </div>
    );
  }

  if (error || !data) {
    return (
      <div>
        <PageHeader title="Team" />
        <ErrorBanner
          message={errorMessage(error, "Couldn't load your team.")}
          onRetry={() => refetch()}
        />
      </div>
    );
  }

  const { members, memberships, seats_used, seat_limit, plan } = data;
  // Revoked rows are audit history — they hold no seat and aren't actionable.
  const liveMembers = members.filter((m) => m.status !== "revoked");
  const seatsFull = seat_limit > 0 && seats_used >= seat_limit;

  return (
    <div>
      <PageHeader
        title="Team"
        info={
          <>
            Inviting someone shares <strong>every site on your account</strong>,
            now and in future. Members can do everything except delete sites,
            manage billing, and manage the team. Viewers can only read.
          </>
        }
      />

      {actionError && (
        <div className="mb-4 rounded-md border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
          {actionError}
        </div>
      )}

      {/* ── Your team ─────────────────────────────────────── */}
      <Card className="mb-6">
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <CardTitle className="text-base">Your team</CardTitle>
              <CardDescription>
                People you&apos;ve invited to your workspace.
              </CardDescription>
            </div>
            {seat_limit > 0 && (
              <div className="shrink-0 text-sm text-muted-foreground">
                <span className="font-medium text-foreground">
                  {seats_used} of {seat_limit}
                </span>{" "}
                seats
              </div>
            )}
          </div>
        </CardHeader>
        <CardContent className="space-y-5">
          {seat_limit === 0 ? (
            <div className="rounded-lg border bg-muted/40 p-4">
              <p className="font-medium text-foreground">
                Team seats are included in Max — 5 seats
              </p>
              <p className="mt-1 text-sm text-muted-foreground">
                Share every site on your account with teammates, with member and
                viewer access levels.
              </p>
              <Button
                className="mt-3"
                size="sm"
                onClick={() =>
                  setUpgradeReason(
                    "Team seats are included in Max. Upgrade to share your workspace."
                  )
                }
              >
                Upgrade to Max
              </Button>
            </div>
          ) : (
            <form
              className="flex flex-wrap items-end gap-2"
              onSubmit={(e) => {
                e.preventDefault();
                if (!email.trim() || inviteMut.isPending) return;
                setActionError(null);
                inviteMut.mutate();
              }}
            >
              <div className="min-w-[220px] flex-1">
                <Input
                  type="email"
                  required
                  placeholder="teammate@company.com"
                  aria-label="Teammate email"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  disabled={inviteMut.isPending}
                />
              </div>
              <Select
                value={role}
                onValueChange={(v) => setRole(v as InviteRole)}
              >
                <SelectTrigger className="w-[140px]" aria-label="Invite role">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="member">Member</SelectItem>
                  <SelectItem value="viewer">Viewer</SelectItem>
                </SelectContent>
              </Select>
              <Button
                type="submit"
                disabled={inviteMut.isPending || !email.trim() || seatsFull}
                title={seatsFull ? "All seats are in use" : undefined}
              >
                {inviteMut.isPending ? "Sending…" : "Send invite"}
              </Button>
            </form>
          )}

          {liveMembers.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No one else has access yet.
            </p>
          ) : (
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Person</TableHead>
                  <TableHead>Role</TableHead>
                  <TableHead>Status</TableHead>
                  <TableHead className="text-right">Actions</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {liveMembers.map((member) => (
                  <TableRow key={member.id}>
                    <TableCell>
                      <div className="font-medium text-foreground">
                        {member.member_name || member.email}
                      </div>
                      {member.member_name && (
                        <div className="text-xs text-muted-foreground">
                          {member.email}
                        </div>
                      )}
                    </TableCell>
                    <TableCell>
                      <Select
                        value={member.role}
                        onValueChange={(v) =>
                          roleMut.mutate({ id: member.id, role: v as InviteRole })
                        }
                      >
                        <SelectTrigger
                          className="w-[130px]"
                          aria-label={`Role for ${member.email}`}
                        >
                          <SelectValue />
                        </SelectTrigger>
                        <SelectContent>
                          <SelectItem value="member">Member</SelectItem>
                          <SelectItem value="viewer">Viewer</SelectItem>
                        </SelectContent>
                      </Select>
                    </TableCell>
                    <TableCell>
                      {member.status === "pending" && member.expired ? (
                        <StatusBadge status="pending" label="Expired" tone="neutral" />
                      ) : (
                        <StatusBadge status={member.status} />
                      )}
                    </TableCell>
                    <TableCell>
                      <div className="flex justify-end gap-2">
                        {member.accept_url && (
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => copyAcceptUrl(member)}
                          >
                            {copiedId === member.id ? "Copied!" : "Copy link"}
                          </Button>
                        )}
                        <Button
                          variant="ghost"
                          size="sm"
                          className="text-muted-foreground hover:text-destructive"
                          onClick={() => handleRevoke(member)}
                          disabled={revokeMut.isPending}
                        >
                          {member.status === "pending" ? "Revoke" : "Remove"}
                        </Button>
                      </div>
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
          )}

          {seat_limit > 0 && (
            <p className="text-xs text-muted-foreground">
              Pending invites hold a seat until they&apos;re accepted or revoked.
            </p>
          )}
        </CardContent>
      </Card>

      {/* ── Shared with you ───────────────────────────────── */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Shared with you</CardTitle>
          <CardDescription>
            Workspaces you&apos;ve been invited into.
          </CardDescription>
        </CardHeader>
        <CardContent>
          {memberships.length === 0 ? (
            <p className="text-sm text-muted-foreground">
              No one has shared their workspace with you.
            </p>
          ) : (
            <ul className="divide-y">
              {memberships.map((m) => (
                <li
                  key={m.id}
                  className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-foreground">
                      {m.owner_name}
                    </div>
                    <div className="truncate text-xs text-muted-foreground">
                      {m.owner_email}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusBadge status={m.role} tone="info" />
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-muted-foreground hover:text-destructive"
                      onClick={() => handleLeave(m)}
                      disabled={leaveMut.isPending}
                    >
                      Leave
                    </Button>
                  </div>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <UpgradeModal
        open={upgradeReason !== null}
        onOpenChange={(open) => !open && setUpgradeReason(null)}
        currentPlan={plan}
        reason={upgradeReason ?? ""}
      />
    </div>
  );
}
