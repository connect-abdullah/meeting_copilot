"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { http, type MeetingListItem, type MeUser } from "@/lib/https";

function statusLabel(status: string) {
  switch (status) {
    case "COMPLETED":
      return "Processed ✓";
    case "AI_PROCESSING":
    case "TRANSCRIPT_PROCESSING":
      return "Processing...";
    case "FAILED":
      return "Failed";
    case "TRANSCRIPT_UNAVAILABLE":
      return "Transcript unavailable";
    case "WAITING_FOR_MEETING":
      return "Waiting for meeting";
    default:
      return status;
  }
}

function formatDate(value?: string | null) {
  if (!value) return "Date pending";
  return new Date(value).toLocaleDateString(undefined, {
    year: "numeric",
    month: "short",
    day: "numeric",
  });
}

export default function DashboardPage() {
  const me = useQuery({
    queryKey: ["me"],
    queryFn: async () => (await http.get<MeUser>("/auth/me")).data,
  });

  const meetings = useQuery({
    queryKey: ["meetings"],
    queryFn: async () => (await http.get<MeetingListItem[]>("/meetings")).data,
    refetchInterval: (query) => {
      const items = query.state.data || [];
      const pending = items.some((m) =>
        ["AI_PROCESSING", "TRANSCRIPT_PROCESSING", "WAITING_FOR_MEETING"].includes(m.status),
      );
      return pending ? 4000 : false;
    },
  });

  return (
    <main className="mx-auto min-h-screen max-w-4xl px-6 py-10">
      <header className="mb-10 flex items-end justify-between gap-4">
        <div>
          <Link href="/" className="font-display text-2xl text-white">
            Meeting Copilot
          </Link>
          <h1 className="mt-4 text-3xl font-semibold text-white">Meetings</h1>
          <p className="mt-1 text-sm text-[var(--muted)]">
            {me.data?.email ? `Signed in as ${me.data.email}` : "Loading session…"}
          </p>
        </div>
      </header>

      {meetings.isLoading && <p className="text-[var(--muted)]">Loading meetings…</p>}
      {meetings.isError && <p className="text-red-300">Could not load meetings.</p>}

      <div className="space-y-4">
        {(meetings.data || []).map((meeting) => (
          <Link
            key={meeting.id}
            href={`/dashboard/meetings/${meeting.id}`}
            className="block border-b border-white/10 py-5 transition hover:border-[var(--accent)]/50"
          >
            <div className="flex items-start justify-between gap-4">
              <div>
                <h2 className="text-xl text-white">{meeting.title || "Untitled meeting"}</h2>
                <p className="mt-1 text-sm text-[var(--muted)]">{formatDate(meeting.start_time)}</p>
              </div>
              <span className="text-sm text-teal-200">{statusLabel(meeting.status)}</span>
            </div>
          </Link>
        ))}
        {!meetings.isLoading && (meetings.data || []).length === 0 && (
          <p className="text-[var(--muted)]">
            No meetings yet. Host a Google Meet with transcription enabled — results appear here
            automatically.
          </p>
        )}
      </div>
    </main>
  );
}
