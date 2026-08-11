"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  http,
  type InsightsPayload,
  type MeetingDetail,
  type TranscriptPayload,
} from "@/lib/https";

export default function MeetingDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params.id;

  const meeting = useQuery({
    queryKey: ["meeting", id],
    queryFn: async () => (await http.get<MeetingDetail>(`/meetings/${id}`)).data,
    refetchInterval: (q) => {
      const status = q.state.data?.status;
      return status && ["AI_PROCESSING", "TRANSCRIPT_PROCESSING"].includes(status) ? 4000 : false;
    },
  });

  const insights = useQuery({
    queryKey: ["insights", id],
    queryFn: async () => (await http.get<InsightsPayload>(`/meetings/${id}/insights`)).data,
    refetchInterval: (q) => (q.state.data?.status === "COMPLETED" ? false : 4000),
  });

  const transcript = useQuery({
    queryKey: ["transcript", id],
    queryFn: async () => (await http.get<TranscriptPayload>(`/meetings/${id}/transcript`)).data,
  });

  const m = meeting.data;
  const i = insights.data;

  return (
    <main className="mx-auto min-h-screen max-w-3xl px-6 py-10">
      <Link href="/dashboard" className="text-sm text-teal-200 hover:underline">
        ← Meetings
      </Link>

      <h1 className="mt-6 font-display text-4xl text-white">{m?.title || "Meeting"}</h1>
      <p className="mt-2 text-sm text-[var(--muted)]">Status: {m?.status || "…"}</p>

      {m?.participants?.length ? (
        <p className="mt-2 text-sm text-[var(--muted)]">
          Participants: {m.participants.map((p) => p.display_name || "Unknown").join(", ")}
        </p>
      ) : null}

      <section className="mt-10">
        <h2 className="text-lg font-semibold tracking-wide text-white">Summary</h2>
        <div className="mt-2 h-px bg-white/15" />
        <p className="mt-4 whitespace-pre-wrap text-[var(--muted)]">
          {i?.summary || (i?.status === "FAILED" ? i.processing_error : "Processing…")}
        </p>
      </section>

      <section className="mt-10">
        <h2 className="text-lg font-semibold tracking-wide text-white">Key Points</h2>
        <div className="mt-2 h-px bg-white/15" />
        <ul className="mt-4 list-disc space-y-2 pl-5 text-[var(--muted)]">
          {(i?.key_points || []).map((point) => (
            <li key={point}>{point}</li>
          ))}
          {!i?.key_points?.length && <li>None yet</li>}
        </ul>
      </section>

      <section className="mt-10">
        <h2 className="text-lg font-semibold tracking-wide text-white">Decisions</h2>
        <div className="mt-2 h-px bg-white/15" />
        <ul className="mt-4 space-y-2 text-[var(--muted)]">
          {(i?.decisions || []).map((d) => (
            <li key={d}>✓ {d}</li>
          ))}
          {!i?.decisions?.length && <li>None</li>}
        </ul>
      </section>

      <section className="mt-10">
        <h2 className="text-lg font-semibold tracking-wide text-white">Action Items</h2>
        <div className="mt-2 h-px bg-white/15" />
        <ul className="mt-4 space-y-2 text-[var(--muted)]">
          {(i?.action_items || []).map((a, idx) => (
            <li key={`${a.task}-${idx}`}>
              □ {a.owner || "Unassigned"} — {a.task}
              {a.deadline ? ` (by ${a.deadline})` : ""}
            </li>
          ))}
          {!i?.action_items?.length && <li>None</li>}
        </ul>
      </section>

      <section className="mt-10">
        <h2 className="text-lg font-semibold tracking-wide text-white">Open Questions</h2>
        <div className="mt-2 h-px bg-white/15" />
        <ul className="mt-4 space-y-2 text-[var(--muted)]">
          {(i?.open_questions || []).map((q) => (
            <li key={q}>? {q}</li>
          ))}
          {!i?.open_questions?.length && <li>None</li>}
        </ul>
      </section>

      <section className="mt-10 mb-16">
        <h2 className="text-lg font-semibold tracking-wide text-white">Transcript</h2>
        <div className="mt-2 h-px bg-white/15" />
        <div className="mt-4 space-y-4">
          {(transcript.data?.segments || []).map((seg) => (
            <div key={seg.index}>
              <p className="text-sm font-semibold text-teal-200">{seg.speaker || "Unknown"}:</p>
              <p className="text-[var(--muted)]">{seg.text}</p>
            </div>
          ))}
          {!transcript.data?.segments?.length && (
            <p className="text-[var(--muted)]">Transcript not available yet.</p>
          )}
        </div>
      </section>
    </main>
  );
}
