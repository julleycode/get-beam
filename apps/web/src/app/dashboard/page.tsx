"use client";

import { useEffect, useState, type ComponentType } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { RefreshCw, Trash2, Users, FileText, Megaphone, AtSign, Target } from "lucide-react";
import { api, Site } from "@/lib/api";
import { SiteCardSkeleton } from "@/components/skeletons";
import { ErrorBanner } from "@/components/error-banner";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { StatTile } from "@/components/stat-tile";
import { AskAi } from "@/components/ask-ai";
import { EngageTrackRecord } from "@/components/engage-track-record";
import { TodayActions } from "@/components/today-actions";
import { UsageWarningBanner } from "@/components/usage-warning-banner";

const QUICK_ACTIONS: {
  href: string;
  title: string;
  subtitle: string;
  icon: ComponentType<{ className?: string }>;
}[] = [
  { href: "/dashboard/visitors", title: "Find leads", subtitle: "See who's visiting", icon: Users },
  { href: "/dashboard/drafts", title: "Review drafts", subtitle: "Approve AI replies", icon: FileText },
  { href: "/dashboard/campaigns", title: "Create a campaign", subtitle: "Reach a segment", icon: Megaphone },
  { href: "/dashboard/social-accounts", title: "Connect socials", subtitle: "Engage on their turf", icon: AtSign },
];

function OverviewSkeleton() {
  return (
    <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
      <SiteCardSkeleton />
      <SiteCardSkeleton />
      <SiteCardSkeleton />
    </div>
  );
}

function SiteCard({
  site,
  onDeleted,
}: {
  site: Site;
  onDeleted: (siteId: string) => void;
}) {
  // Absent role = owner (older backend / constructions that don't set it).
  // Advisory only — the backend is the enforcement point.
  const role = site.role ?? "owner";
  const isOwner = role === "owner";

  // Local pixel status so a successful re-verify flips the card immediately
  // without refetching the whole site list.
  const [pixelVerified, setPixelVerified] = useState(site.pixel_verified);
  const [verifying, setVerifying] = useState(false);
  const [verifyMessage, setVerifyMessage] = useState<string | null>(null);
  const [shotFailed, setShotFailed] = useState(false);

  // Delete-site confirm dialog state.
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);

  async function handleDelete() {
    setDeleting(true);
    setDeleteError(null);
    try {
      await api.deleteSite(site.site_id);
      // Card removed by the parent (updates local list + drops stale caches).
      onDeleted(site.site_id);
    } catch (err) {
      setDeleteError(
        err instanceof Error ? err.message : "Couldn't delete the site. Try again."
      );
      setDeleting(false);
    }
  }

  // Free, key-less landing-page screenshot (WordPress mShots). First hit may
  // return a "generating" placeholder; on error we fall back to a gradient.
  const shot = `https://s0.wp.com/mshots/v1/${encodeURIComponent(site.url)}?w=1200`;

  // Shared cache key with TodayActions (queryClient.fetchQuery) — one stats
  // request per site, and cached across navigation back to Overview.
  const { data: stats } = useQuery({
    queryKey: ["visitor-stats", site.site_id],
    queryFn: () => api.getVisitorStats(site.site_id),
  });

  // Same cache key shape as the Outcomes page (30-day report), so navigating
  // there is instant and this card never adds a second copy of the data.
  const { data: outcomeReport } = useQuery({
    queryKey: ["outcomes-report", site.site_id, 30],
    queryFn: () => api.getOutcomesReport(site.site_id, 30),
  });
  const outcomes30 = outcomeReport?.totals;

  async function handleVerify() {
    setVerifying(true);
    setVerifyMessage(null);
    try {
      const result = await api.verifyPixel(site.site_id);
      setPixelVerified(result.verified);
      if (!result.verified) {
        setVerifyMessage(result.message || "Pixel not detected yet. Check the install snippet in Settings.");
      }
    } catch (err) {
      setVerifyMessage(err instanceof Error ? err.message : "Verification failed. Try again.");
    } finally {
      setVerifying(false);
    }
  }

  return (
    <Card className="overflow-hidden">
      {/* Cover: a screenshot of the site's landing page. */}
      <div className="relative aspect-[16/9] w-full bg-gradient-to-br from-primary/15 via-secondary to-info/15">
        {!shotFailed && (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={shot}
            alt={`${site.name} landing page`}
            loading="lazy"
            onError={() => setShotFailed(true)}
            className="absolute inset-0 h-full w-full object-cover object-top"
          />
        )}
      </div>

      <CardHeader>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <CardTitle className="truncate text-base">
              {site.name}
              {!isOwner && (
                <span className="ml-2 align-middle text-xs font-normal text-muted-foreground">
                  Shared · {role}
                </span>
              )}
            </CardTitle>
            <CardDescription className="truncate">{site.url}</CardDescription>
          </div>
          <Link href={`/dashboard/visitors?site=${site.site_id}`} className="shrink-0">
            <Button size="sm">Beaming</Button>
          </Link>
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {/* Pixel status + re-verify (above the numbers) */}
        <div className="space-y-1.5">
          <div className="flex items-center gap-1.5 text-xs">
            {pixelVerified ? (
              <>
                <span className="h-2 w-2 rounded-full bg-success" />
                <span className="text-muted-foreground">Pixel active</span>
              </>
            ) : (
              <>
                <span className="h-2 w-2 rounded-full bg-warning" />
                <span className="font-medium text-warning">Pixel not verified</span>
                {role !== "viewer" && (
                <Button
                  variant="outline"
                  size="icon"
                  onClick={handleVerify}
                  disabled={verifying}
                  title={verifying ? "Checking…" : "Re-verify pixel"}
                  aria-label={verifying ? "Checking pixel" : "Re-verify pixel"}
                  className="ml-1 h-6 w-6"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${verifying ? "animate-spin" : ""}`} />
                </Button>
                )}
                {role !== "viewer" && (
                <Link
                  href={`/dashboard/onboarding?site=${site.site_id}&step=install`}
                  className="ml-1 text-[11px] font-medium text-warning underline-offset-2 hover:underline"
                >
                  Finish setup →
                </Link>
                )}
              </>
            )}
          </div>
          {verifyMessage && !pixelVerified && (
            <p className="text-[11px] text-muted-foreground">{verifyMessage}</p>
          )}
        </div>

        {/* Stats row */}
        {stats && stats.total_visitors > 0 && (
          <div className="grid grid-cols-3 gap-2">
            <StatTile label="Visitors" value={stats.total_visitors} />
            <StatTile label="Identified" value={stats.identified} tone="info" />
            <StatTile label="Enriched" value={stats.enriched} tone="success" />
          </div>
        )}

        {/* Outcomes strip: only once there's something to brag about. */}
        {outcomes30 && outcomes30.conversions > 0 && (
          <Link
            href={`/dashboard/outcomes?site=${site.site_id}`}
            className="flex items-center gap-1.5 rounded-md bg-secondary/60 px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:text-foreground"
          >
            <Target className="h-3.5 w-3.5 text-primary" />
            <span>
              <span className="font-medium text-foreground">
                {outcomes30.conversions} conversion{outcomes30.conversions !== 1 ? "s" : ""}
              </span>
              {" last 30d"}
              {outcomes30.attributed_revenue_cents > 0 && (
                <>
                  {" · "}
                  <span className="font-medium text-primary">
                    ${(outcomes30.attributed_revenue_cents / 100).toLocaleString()}
                  </span>
                  {" from Beam"}
                </>
              )}
            </span>
            <span className="ml-auto">→</span>
          </Link>
        )}

        {/* Delete site — owner only; visible but low-emphasis so it isn't a
            mis-click magnet. */}
        {isOwner && (
        <div className="flex justify-end border-t pt-3">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setDeleteError(null);
              setConfirmOpen(true);
            }}
            className="h-7 gap-1.5 text-xs text-muted-foreground hover:text-destructive"
          >
            <Trash2 className="h-3.5 w-3.5" />
            Delete
          </Button>
        </div>
        )}
      </CardContent>

      {/* Confirm dialog — destructive, no undo. */}
      <Dialog open={confirmOpen} onOpenChange={(open) => !deleting && setConfirmOpen(open)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Delete this site?</DialogTitle>
            <DialogDescription>
              This permanently deletes <span className="font-medium text-foreground">{site.name}</span>{" "}
              and all of its data: every visitor, identity, segment, campaign, and event.
              This can&apos;t be undone.
            </DialogDescription>
            <p className="text-sm text-destructive">
              Your installed pixel will also stop working — the tracking snippet on
              your website will start being rejected until you re-add this site or
              install a new snippet.
            </p>
          </DialogHeader>
          {deleteError && (
            <p className="text-sm text-destructive">{deleteError}</p>
          )}
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setConfirmOpen(false)}
              disabled={deleting}
            >
              Cancel
            </Button>
            <Button variant="destructive" onClick={handleDelete} disabled={deleting}>
              {deleting ? "Deleting…" : "Delete"}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </Card>
  );
}

function BeamLoopWidget() {
  const { data: roi } = useQuery({
    queryKey: ["engagement-roi", 7],
    queryFn: () => api.getEngagementRoi(7),
  });

  if (!roi) return null;

  // Only show widget if there is activity to display
  const hasActivity = roi.total_engagements > 0 || roi.new_visitors_attributed > 0;

  return (
    <Card className="mb-6 border-info/30 bg-info-muted">
      <CardHeader className="pb-2">
        <CardTitle className="text-sm font-medium text-info">
          Your Beam Loop this week
        </CardTitle>
        <CardDescription className="text-xs">
          Engagements driving new visitors back to your site
        </CardDescription>
      </CardHeader>
      <CardContent>
        {hasActivity ? (
          <p className="text-sm font-medium">
            <span className="font-mono font-bold tabular-nums text-info">{roi.total_engagements}</span>
            {" engagements"}
            <span className="mx-2 text-muted-foreground">→</span>
            <span className="font-mono font-bold tabular-nums text-success">{roi.new_visitors_attributed}</span>
            {" new visitors"}
            <span className="mx-2 text-muted-foreground">→</span>
            <span className="font-mono font-bold tabular-nums text-primary">{roi.identified_from_engagement}</span>
            {" identified"}
          </p>
        ) : (
          <p className="text-xs text-muted-foreground">
            No engagement activity yet.{" "}
            <Link href="/dashboard/drafts" className="text-info underline">
              Approve a draft
            </Link>{" "}
            to start the flywheel.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function DashboardContent({
  onSitesLoaded,
  onError,
  retryKey,
}: {
  onSitesLoaded: (sites: Site[]) => void;
  onError: (message: string) => void;
  retryKey: number;
}) {
  const router = useRouter();
  const qc = useQueryClient();

  useEffect(() => {
    const settle = (sites: Site[]) => {
      onSitesLoaded(sites);
      if (sites.length === 0) {
        // First-run funnel: route a brand-new, zero-site user through onboarding
        // (welcome → add site). Once they've been through it — either they
        // created a site, or they deliberately hit "Exit to dashboard" — the
        // persistent flag stops the redirect for good, so exiting isn't undone
        // on the next reload/login and the empty dashboard stays reachable.
        let onboarded = false;
        try {
          onboarded = localStorage.getItem("beam_onboarded_v1") === "1";
        } catch {
          /* storage blocked — fall through to the default redirect */
        }
        if (!onboarded) router.push("/dashboard/onboarding?welcome=1");
      }
    };
    // One round-trip: sites + per-site stats. Seed the ["visitor-stats", id]
    // cache so SiteCard and TodayActions read it instead of refetching.
    api
      .getDashboardOverview()
      .then((o) => {
        for (const [siteId, stats] of Object.entries(o.stats)) {
          qc.setQueryData(["visitor-stats", siteId], stats);
        }
        settle(o.sites);
      })
      .catch(() => {
        // Aggregate endpoint not available (e.g. backend not yet deployed) —
        // fall back to the original per-call path.
        api.listSites().then(settle).catch((e: Error) => onError(e.message));
      });
  }, [router, onSitesLoaded, onError, retryKey, qc]);

  return null;
}

export default function DashboardPage() {
  const qc = useQueryClient();
  const [sites, setSites] = useState<Site[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState(0);
  const [showAllSites, setShowAllSites] = useState(false);

  const { data: me } = useQuery({
    queryKey: ["me"],
    queryFn: () => api.getMe(),
    staleTime: 5 * 60_000,
  });
  const firstName = me?.full_name?.trim().split(/\s+/)[0] || "there";

  const handleSites = useState(() => (s: Site[]) => {
    setSites(s);
    setLoaded(true);
  })[0];

  // Drop a just-deleted site from the visible list and evict its stale caches
  // (the dashboard holds sites in local state, seeded from getDashboardOverview).
  const handleSiteDeleted = (siteId: string) => {
    setSites((prev) => prev.filter((s) => s.site_id !== siteId));
    qc.removeQueries({ queryKey: ["visitor-stats", siteId] });
    qc.invalidateQueries({ queryKey: ["dashboard-overview"] });
    qc.invalidateQueries({ queryKey: ["sites"] });
  };

  const content = (
    <>
      <DashboardContent
        onSitesLoaded={handleSites}
        onError={setError}
        retryKey={retryKey}
      />
      {error ? (
        <ErrorBanner
          message={`Couldn't load your sites: ${error}`}
          onRetry={() => {
            setError(null);
            setRetryKey((k) => k + 1);
          }}
        />
      ) : !loaded ? (
        <OverviewSkeleton />
      ) : (
        <div className="space-y-8">
          {/* Greeting */}
          <div className="flex items-start justify-between gap-4">
            <div>
              <h1 className="font-serif text-2xl font-semibold tracking-tight">
                Hey {firstName}, ready to get started?
              </h1>
              <p className="mt-1 text-sm text-muted-foreground">
                Here&apos;s what&apos;s happening across your sites.
              </p>
            </div>
            <Link href="/dashboard/onboarding">
              <Button size="sm">Add site</Button>
            </Link>
          </div>

          {/* Usage nudge — appears once monthly identify usage nears the cap */}
          <UsageWarningBanner />

          {/* 1. Ask Beam anything */}
          <AskAi siteId={sites[0]?.site_id} />

          {/* 2. Today's actions (real data) */}
          <TodayActions sites={sites} />

          {/* 3. Your sites — first 3, rest behind "See all" */}
          <div className="space-y-3">
            <div className="flex items-center justify-between">
              <h2 className="font-serif text-lg font-semibold tracking-tight">
                Your sites
              </h2>
              {sites.length > 3 && (
                <Button
                  variant="ghost"
                  size="sm"
                  onClick={() => setShowAllSites((v) => !v)}
                >
                  {showAllSites ? "Show less" : `See all ${sites.length}`}
                </Button>
              )}
            </div>
            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {(showAllSites ? sites : sites.slice(0, 3)).map((site) => (
                <SiteCard key={site.site_id} site={site} onDeleted={handleSiteDeleted} />
              ))}
            </div>
          </div>

          {/* 4. Features / quick actions */}
          <div className="space-y-3">
            <h2 className="font-serif text-lg font-semibold tracking-tight">
              Quick actions
            </h2>
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {QUICK_ACTIONS.map((qa) => (
                <Link key={qa.href} href={qa.href}>
                  <Card className="h-full transition-colors hover:bg-secondary/50">
                    <CardContent className="flex items-start gap-3 p-4">
                      <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-secondary text-primary">
                        <qa.icon className="h-5 w-5" />
                      </span>
                      <div>
                        <p className="text-sm font-medium">{qa.title}</p>
                        <p className="text-xs text-muted-foreground">{qa.subtitle}</p>
                      </div>
                    </CardContent>
                  </Card>
                </Link>
              ))}
            </div>
          </div>

          {/* Beam Loop — engagement flywheel, secondary */}
          <BeamLoopWidget />

          {/* Reply track record — the evidence behind each approach */}
          <EngageTrackRecord sites={sites} />
        </div>
      )}
    </>
  );

  // The Clerk token gate now lives in the dashboard layout (ClerkTokenGate),
  // so every page — not just Overview — waits for the token before fetching.
  return content;
}
