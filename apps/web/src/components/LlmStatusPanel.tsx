"use client";

import { useEffect, useState } from "react";

import { uz } from "@/i18n/uz";
import { api, type LlmStatus } from "@/lib/api";

const t = uz.llm;

export function LlmStatusPanel() {
  const [data, setData] = useState<LlmStatus | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let ignore = false;
    api
      .llmStatus()
      .then((d) => !ignore && setData(d))
      .catch(() => !ignore && setFailed(true));
    return () => {
      ignore = true;
    };
  }, []);

  return (
    <section className="card" aria-busy={!data && !failed}>
      <header className="card-header">
        <h2>{t.title}</h2>
      </header>
      {failed && (
        <p className="error" role="alert">
          {uz.status.unreachable}
        </p>
      )}
      {data && (
        <>
          <p className="muted">
            {t.routing}: {t.routingModes[data.routing]} · {t.cloud}: {data.cloud_enabled ? t.cloudOn : t.cloudOff}
          </p>
          <ul className="status-list">
            {data.providers.map((p) => (
              <li key={p.name} data-testid={`llm-${p.name}`} data-state={p.status}>
                <span className={`dot dot-${p.status === "ok" ? "ok" : p.status === "not_configured" || p.status === "disabled" ? "idle" : "error"}`} aria-hidden />
                <span className="label">
                  {p.name} <span className={`badge badge-${p.locality}`}>{p.locality === "local" ? t.local : t.cloudLabel}</span>
                </span>
                <span className="state">{t.states[p.status]}</span>
                {(p.model || p.detail) && <span className="note">{[p.model, p.detail].filter(Boolean).join(" — ")}</span>}
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
