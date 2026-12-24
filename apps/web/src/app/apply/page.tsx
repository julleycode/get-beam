"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "@/lib/api";
import {
  COMPANY_SIZE_OPTIONS,
  ROLE_OPTIONS,
  VISITOR_OPTIONS,
  planFromSearch,
} from "@/lib/apply-options";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";

const EMPTY = {
  email: "",
  site_url: "",
  business_description: "",
  use_case: "",
  monthly_visitors: "",
  role: "",
  company_size: "",
  x_handle: "",
};

type Field = keyof typeof EMPTY;

function ChoiceField({
  id,
  label,
  options,
  value,
  onChange,
}: {
  id: Field;
  label: string;
  options: readonly { value: string; label: string }[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <div className="space-y-2">
      <Label htmlFor={id}>{label}</Label>
      <select
        id={id}
        required
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="flex h-10 w-full rounded-md border border-input bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-ring focus:ring-offset-2"
      >
        <option value="" disabled>
          Choose one
        </option>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}

export default function ApplyPage() {
  const [form, setForm] = useState(EMPTY);
  const [plan, setPlan] = useState<{ id: string; name: string } | null>(null);
  const [state, setState] = useState<"idle" | "sending" | "done">("idle");
  const [error, setError] = useState("");

  useEffect(() => {
    setPlan(planFromSearch(window.location.search));
  }, []);

  const set = (field: Field) => (value: string) =>
    setForm((current) => ({ ...current, [field]: value }));

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setState("sending");
    setError("");
    try {
      const { status } = await api.submitApplication({
        ...form,
        x_handle: form.x_handle || undefined,
        plan_interest: plan?.id,
      });
      if (status === "ok") {
        setState("done");
        return;
      }
      setError(
        status === "invalid"
          ? "Check the email address and try again."
          : "We couldn't save your application. Try again in a minute."
      );
    } catch {
      setError("We couldn't send your application. Try again in a minute.");
    }
    setState("idle");
  }

  if (state === "done") {
    return (
      <main className="flex min-h-screen items-center justify-center p-6">
        <div className="max-w-md space-y-3 text-center" role="status">
          <h1 className="font-serif text-3xl font-semibold tracking-tight">
            You&apos;re on the list
          </h1>
          <p className="text-muted-foreground">
            We read every application. If it&apos;s a fit, we&apos;ll email an
            invite to <strong className="text-foreground">{form.email}</strong>.
            Sign up with that same address.
          </p>
          <Link href="/" className="inline-block text-sm underline">
            Back to Beam
          </Link>
        </div>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-xl px-6 py-12 sm:py-16">
      <h1 className="font-serif text-3xl font-semibold tracking-tight">
        Apply for Beam
      </h1>
      <p className="mt-2 text-muted-foreground">
        Tell us about your site and what you want to do with Beam.
      </p>
      {plan ? (
        <p className="mt-4 text-sm">
          Plan you picked: <strong>{plan.name}</strong>
        </p>
      ) : null}

      <form onSubmit={handleSubmit} className="mt-8 space-y-5">
        <div className="space-y-2">
          <Label htmlFor="email">Work email</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            required
            maxLength={320}
            value={form.email}
            onChange={(e) => set("email")(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="site_url">Website</Label>
          <Input
            id="site_url"
            inputMode="url"
            placeholder="example.com"
            required
            maxLength={1900}
            value={form.site_url}
            onChange={(e) => set("site_url")(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="business_description">What does your business do?</Label>
          <Textarea
            id="business_description"
            required
            maxLength={1000}
            value={form.business_description}
            onChange={(e) => set("business_description")(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="use_case">How do you plan to use Beam?</Label>
          <Textarea
            id="use_case"
            required
            maxLength={1000}
            value={form.use_case}
            onChange={(e) => set("use_case")(e.target.value)}
          />
        </div>
        <div className="grid gap-5 sm:grid-cols-3">
          <ChoiceField
            id="monthly_visitors"
            label="Monthly visitors"
            options={VISITOR_OPTIONS}
            value={form.monthly_visitors}
            onChange={set("monthly_visitors")}
          />
          <ChoiceField
            id="role"
            label="Your role"
            options={ROLE_OPTIONS}
            value={form.role}
            onChange={set("role")}
          />
          <ChoiceField
            id="company_size"
            label="Company size"
            options={COMPANY_SIZE_OPTIONS}
            value={form.company_size}
            onChange={set("company_size")}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="x_handle">X handle (optional)</Label>
          <Input
            id="x_handle"
            placeholder="@you"
            maxLength={40}
            value={form.x_handle}
            onChange={(e) => set("x_handle")(e.target.value)}
          />
          <p className="text-xs text-muted-foreground">
            If you share it, we may credit you publicly as an early user.
          </p>
        </div>

        {error ? (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        ) : null}
        <Button type="submit" className="w-full" disabled={state === "sending"}>
          {state === "sending" ? "Sending…" : "Send application"}
        </Button>
      </form>
    </main>
  );
}
