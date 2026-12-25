"use client";

import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { api, Campaign } from "@/lib/api";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";

/** Saved by the API on `campaign.plan` once the owner changes the AI's copy. */
export interface EmailEdit {
  ai_subject: string;
  ai_body: string;
  note: string | null;
  edited_at: string;
}

interface CampaignEmailEditorProps {
  siteId: string;
  campaignId: string;
  subject: string;
  body: string;
  edit?: EmailEdit;
  onSaved: (campaign: Campaign) => void;
  onCancel: () => void;
}

export function CampaignEmailEditor({
  siteId,
  campaignId,
  subject: initialSubject,
  body: initialBody,
  edit,
  onSaved,
  onCancel,
}: CampaignEmailEditorProps) {
  const [subject, setSubject] = useState(initialSubject);
  const [body, setBody] = useState(initialBody);
  const [note, setNote] = useState(edit?.note ?? "");

  const save = useMutation({
    mutationFn: () =>
      api.updateCampaignEmail(siteId, campaignId, {
        subject,
        body,
        note: note.trim() || null,
      }),
    onSuccess: onSaved,
  });

  return (
    <form
      className="space-y-4"
      onSubmit={(e) => {
        e.preventDefault();
        save.mutate();
      }}
    >
      <div className="space-y-1.5">
        <label htmlFor="email-subject" className="text-sm font-medium">
          Subject
        </label>
        <Input
          id="email-subject"
          value={subject}
          maxLength={300}
          onChange={(e) => setSubject(e.target.value)}
        />
      </div>
      <div className="space-y-1.5">
        <label htmlFor="email-body" className="text-sm font-medium">
          Body
        </label>
        <Textarea
          id="email-body"
          rows={12}
          value={body}
          maxLength={20000}
          onChange={(e) => setBody(e.target.value)}
        />
        <p className="text-xs text-muted-foreground">
          Keep placeholders like {"{{first_name}}"} as they are. Beam fills them
          in for each person.
        </p>
      </div>
      <div className="space-y-1.5">
        <label htmlFor="email-note" className="text-sm font-medium">
          Why did you change it? (optional)
        </label>
        <Input
          id="email-note"
          value={note}
          maxLength={500}
          placeholder="Too formal, and the opening was too long"
          onChange={(e) => setNote(e.target.value)}
        />
        <p className="text-xs text-muted-foreground">
          After you launch this campaign, Beam uses your edits to write the next
          one for this site.
        </p>
      </div>

      {save.isError && (
        <p role="alert" className="text-sm text-destructive">
          {(save.error as Error)?.message ?? "Could not save your changes"}
        </p>
      )}

      <div className="flex flex-wrap gap-2">
        <Button
          type="submit"
          size="sm"
          disabled={save.isPending || !subject.trim() || !body.trim()}
        >
          {save.isPending ? "Saving…" : "Save changes"}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          disabled={save.isPending}
          onClick={onCancel}
        >
          Cancel
        </Button>
        {edit && (
          <Button
            type="button"
            size="sm"
            variant="ghost"
            disabled={save.isPending}
            onClick={() => {
              setSubject(edit.ai_subject);
              setBody(edit.ai_body);
              setNote("");
            }}
          >
            Restore AI version
          </Button>
        )}
      </div>
    </form>
  );
}
