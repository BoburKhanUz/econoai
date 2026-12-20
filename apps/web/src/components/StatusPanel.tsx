"use client";

import { useCallback, useEffect, useState } from "react";

import { uz } from "@/i18n/uz";
import { api, type ComponentState, type SystemStatus } from "@/lib/api";

type Row = { key: keyof typeof uz.status.components; state: ComponentState | "unknown"; note?: string; title?: string };

function rowsFrom(s: SystemStatus | null, apiUp: boolean | null): Row[] {
  const t = uz.status;
  return [
    { key: "api", state: apiUp === null ? "unknown" : apiUp ? "ok" : "error" },
    // The backend `detail` strings are technical English (exception names etc.): Uzbek notes are derived from
    // the status itself; the raw detail stays available as a tooltip.
    {
      key: "database",
      state: s?.database.status ?? "unknown",
      note: s?.database.status === "error" ? t.databaseError : undefined,
      title: s?.database.detail,
    },
    {
      key: "pgvector",
      state: s?.pgvector?.status ?? "unknown",
      note: s?.pgvector?.version ?? (s?.pgvector?.status === "error" ? t.pgvectorMissing : undefined),
      title: s?.pgvector?.detail,
    },
    {
      key: "worker",
      state: s?.worker?.status ?? "unknown",
      note:
        s?.worker?.last_seen_seconds_ago !== undefined
          ? t.lastSeen(s.worker.last_seen_seconds_ago)
          : s?.worker?.status === "not_running"
            ? t.noHeartbeat
            : undefined,
      title: s?.worker?.detail,
    },
  ];
}

type Loaded = { status: SystemStatus | null; apiUp: boolean; error: string | null };

// Pure loader: no React state inside, so it can be awaited from an effect.
async function loadStatus(): Promise<Loaded> {
  try {
    await api.health();
  } catch {
    return { status: null, apiUp: false, error: uz.status.unreachable };
  }
  try {
    return { status: await api.status(), apiUp: true, error: null };
  } catch {
    return { status: null, apiUp: true, error: uz.status.unreachable };
  }
}

export function StatusPanel() {
  const [data, setData] = useState<Loaded | null>(null);
  const [loading, setLoading] = useState(true);
  const status = data?.status ?? null;
  const apiUp = data ? data.apiUp : null;
  const error = data?.error ?? null;

  useEffect(() => {
    let ignore = false;
    loadStatus().then((d) => {
      if (!ignore) {
        setData(d);
        setLoading(false);
      }
    });
    return () => {
      ignore = true;
    };
  }, []);

  const refresh = useCallback(() => {
    setLoading(true);
    loadStatus().then((d) => {
      setData(d);
      setLoading(false);
    });
  }, []);

  return (
    <section className="card" aria-busy={loading}>
      <header className="card-header">
        <h2>{uz.status.title}</h2>
        <button type="button" className="secondary small-button" onClick={refresh} disabled={loading}>
          {loading ? uz.status.loading : uz.status.refresh}
        </button>
      </header>
      {error && <p className="error" role="alert">{error}</p>}
      <ul className="status-list">
        {rowsFrom(status, apiUp).map((r) => (
          <li key={r.key} data-testid={`status-${r.key}`} data-state={r.state}>
            <span className={`dot dot-${r.state}`} aria-hidden />
            <span className="label">{uz.status.components[r.key]}</span>
            <span className="state">{uz.status.states[r.state]}</span>
            {r.note && (
              <span className="note" title={r.title}>
                {r.note}
              </span>
            )}
          </li>
        ))}
      </ul>
      {status && (
        <p className="muted status-meta">
          {uz.status.version}: {status.version} · {status.env}
        </p>
      )}
    </section>
  );
}
