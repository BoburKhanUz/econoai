"use client";

import { useState } from "react";

import { uz } from "@/i18n/uz";
import { api } from "@/lib/api";

type Phase = "idle" | "queued" | "running" | "succeeded" | "failed" | "timeout";

export function WorkerCheck() {
  const [phase, setPhase] = useState<Phase>("idle");
  const [detail, setDetail] = useState<string | null>(null);

  async function run() {
    setDetail(null);
    setPhase("queued");
    try {
      const { job_id } = await api.workerCheck();
      const deadline = Date.now() + 15_000;
      while (Date.now() < deadline) {
        const job = await api.job(job_id);
        if (job.status === "succeeded" || job.status === "failed") {
          setPhase(job.status);
          setDetail(job.status === "failed" ? job.error : `#${job.id}`);
          return;
        }
        setPhase(job.status);
        await new Promise((r) => setTimeout(r, 500));
      }
      setPhase("timeout");
    } catch {
      setPhase("failed");
      setDetail(uz.status.unreachable);
    }
  }

  const t = uz.workerCheck;
  const busy = phase === "queued" || phase === "running";
  const label: Record<Phase, string> = {
    idle: "",
    queued: t.queued,
    running: t.running,
    succeeded: t.succeeded,
    failed: t.failed,
    timeout: t.timeout,
  };

  return (
    <section className="card">
      <header className="card-header">
        <h2>{t.title}</h2>
        <button type="button" className="secondary small-button" onClick={() => void run()} disabled={busy}>
          {t.run}
        </button>
      </header>
      {phase !== "idle" && (
        <p data-testid="worker-check-result" data-phase={phase} className={`worker-result ${phase === "succeeded" ? "ok" : busy ? "muted" : "error"}`}>
          {label[phase]}
          {detail ? ` (${detail})` : ""}
        </p>
      )}
    </section>
  );
}
