"use client";

import { useQuery } from "@tanstack/react-query";
import Link from "next/link";
import { connectGoogleUrl, http, type MeUser } from "@/lib/https";

export default function HomePage() {
  const me = useQuery({
    queryKey: ["me"],
    queryFn: async () => {
      try {
        const res = await http.get<MeUser>("/auth/me");
        return res.success ? res.data : null;
      } catch {
        return null;
      }
    },
    retry: false,
  });

  const connected = Boolean(me.data?.google_connected);

  return (
    <main className="relative min-h-screen overflow-hidden">
      <div className="pointer-events-none absolute inset-0">
        <div className="animate-drift absolute -left-24 top-24 h-72 w-72 rounded-full bg-teal-400/10 blur-3xl" />
        <div className="animate-drift absolute bottom-10 right-0 h-80 w-80 rounded-full bg-orange-400/10 blur-3xl [animation-delay:1.5s]" />
      </div>

      <div className="relative mx-auto flex min-h-screen max-w-5xl flex-col justify-center px-6 py-16">
        <p className="animate-rise font-display text-5xl tracking-tight text-white sm:text-7xl md:text-8xl">
          Meeting Copilot
        </p>
        <p className="animate-rise mt-6 max-w-xl text-lg text-[var(--muted)] [animation-delay:120ms] sm:text-xl">
          Automatically turn your Google Meet meetings into useful meeting intelligence.
        </p>

        <div className="animate-rise mt-10 flex flex-wrap items-center gap-4 [animation-delay:220ms]">
          {connected ? (
            <>
              <span className="rounded-md border border-emerald-400/40 bg-emerald-400/10 px-4 py-2 text-sm text-emerald-200">
                Google Connected ✓
              </span>
              <Link
                href="/dashboard"
                className="rounded-md bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:brightness-110"
              >
                Open dashboard
              </Link>
            </>
          ) : (
            <a
              href={connectGoogleUrl()}
              className="rounded-md bg-[var(--accent)] px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:brightness-110"
            >
              Connect Google
            </a>
          )}
        </div>
      </div>
    </main>
  );
}
