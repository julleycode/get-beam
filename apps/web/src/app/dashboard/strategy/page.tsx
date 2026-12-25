"use client";

import { useState } from "react";
import { useSearchParams } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type GtmPlan, type SiteProfile } from "@/lib/api";
import { PageHeader } from "@/components/page-header";
import { SiteSelector } from "@/components/site-selector";
import { PlanEditor } from "@/components/strategy/plan-editor";
import { ProfileEditor } from "@/components/strategy/profile-editor";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const POLL_MS = 4000;

const messageOf = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong");

export default function StrategyPage() {
  const searchParams = useSearchParams();
  const [siteId, setSiteId] = useState(searchParams.get("site") || "");

  return (
    <div>
      <PageHeader
        title="Strategy"
        info="Beam reads your site, you correct what it learned, then it writes a plan for outbound, inbound and AI agents. Your email drafts follow it. Nothing is sent from here."
        actions={<SiteSelector value={siteId} onChange={setSiteId} />}
      />
      {siteId ? (
        <Strategy key={siteId} siteId={siteId} />
      ) : (
        <p className="text-muted-foreground">Select a site to see its strategy.</p>
      )}
    </div>
  );
}

function Strategy({ siteId }: { siteId: string }) {
  const queryClient = useQueryClient();
  const analysisKey = ["site-analysis", siteId];
  const planKey = ["gtm-plan", siteId];

  const analysis = useQuery({
    queryKey: analysisKey,
    queryFn: () => api.getSiteAnalysis(siteId),
    refetchInterval: (q) => (q.state.data?.status === "pending" ? POLL_MS : false),
  });
  const plan = useQuery({ queryKey: planKey, queryFn: () => api.getGtmPlan(siteId) });

  const analyze = useMutation({
    mutationFn: () => api.runSiteAnalysis(siteId),
    onSuccess: (data) => queryClient.setQueryData(analysisKey, data),
  });
  const saveProfile = useMutation({
    mutationFn: (profile: SiteProfile) => api.confirmSiteProfile(siteId, profile),
    onSuccess: (data) => {
      queryClient.setQueryData(analysisKey, data);
      queryClient.invalidateQueries({ queryKey: planKey });
    },
  });
  const generate = useMutation({
    mutationFn: () => api.generateGtmPlan(siteId),
    onSuccess: (data) => queryClient.setQueryData(planKey, data),
  });
  const savePlan = useMutation({
    mutationFn: (next: GtmPlan) => api.saveGtmPlan(siteId, next),
    onSuccess: (data) => queryClient.setQueryData(planKey, data),
  });

  if (analysis.isLoading || plan.isLoading) {
    return <p className="text-muted-foreground">Loading...</p>;
  }
  if (!analysis.data || !plan.data) {
    const reason = messageOf(analysis.error ?? plan.error);
    return (
      <p role="alert" className="text-muted-foreground">
        {reason === "Not Found"
          ? "Strategy isn't switched on for this workspace yet."
          : `Couldn't load your strategy: ${reason}`}
      </p>
    );
  }

  const { status, profile, candidate, budget, message, analyzed_at } = analysis.data;
  const pending = status === "pending";
  const shown = candidate ?? profile;
  const currentPlan = plan.data.plan;

  function handleGenerate() {
    const replace = "Write a new plan? It replaces the current one, including your edits.";
    if (currentPlan && !window.confirm(replace)) return;
    savePlan.reset();
    generate.mutate();
  }

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1.5">
              <CardTitle className="text-base">1. Your company</CardTitle>
              <CardDescription>
                {pending
                  ? "Reading your site. This can take a couple of minutes."
                  : candidate
                    ? "Here's what Beam learned. Fix anything that's wrong, then save."
                    : profile
                      ? "Your plan and email drafts are based on this."
                      : "Beam reads your public site to learn what you sell and who buys it."}
              </CardDescription>
            </div>
            <Button
              size="sm"
              variant={shown ? "outline" : "default"}
              onClick={() => analyze.mutate()}
              disabled={pending || analyze.isPending || !budget.allowed}
            >
              {pending ? "Reading..." : shown ? "Read my site again" : "Read my site"}
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          {message && <p className="text-sm text-muted-foreground">{message}</p>}
          <ErrorText error={analyze.error} />
          {shown && !pending && (
            <ProfileEditor
              key={`${candidate ? "review" : "saved"}-${analyzed_at}`}
              profile={shown}
              needsReview={!!candidate}
              saving={saveProfile.isPending}
              onSave={saveProfile.mutate}
            />
          )}
          <ErrorText error={saveProfile.error} />
          {saveProfile.isSuccess && !candidate && <Saved />}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="space-y-1.5">
              <CardTitle className="text-base">2. Your plan</CardTitle>
              <CardDescription>
                {plan.data.has_profile
                  ? "One buyer, one message, three plays. Email drafts follow what you save here."
                  : "Save your company details first."}
              </CardDescription>
            </div>
            <Button
              size="sm"
              variant={currentPlan ? "outline" : "default"}
              onClick={handleGenerate}
              disabled={!plan.data.has_profile || generate.isPending}
            >
              {generate.isPending ? "Writing..." : currentPlan ? "Write a new plan" : "Write my plan"}
            </Button>
          </div>
        </CardHeader>
        <CardContent className="space-y-3">
          <ErrorText error={generate.error} />
          {currentPlan && (
            <PlanEditor
              key={plan.data.generated_at}
              plan={currentPlan}
              siteId={siteId}
              saving={savePlan.isPending}
              onSave={savePlan.mutate}
            />
          )}
          <ErrorText error={savePlan.error} />
          {savePlan.isSuccess && <Saved />}
        </CardContent>
      </Card>
    </div>
  );
}

function ErrorText({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <p role="alert" className="text-sm text-destructive">
      {messageOf(error)}
    </p>
  );
}

function Saved() {
  return (
    <p role="status" className="text-sm text-muted-foreground">
      Saved.
    </p>
  );
}
