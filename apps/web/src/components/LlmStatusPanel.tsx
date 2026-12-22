"use client";

import { useEffect, useState } from "react";

import { ModelBadge } from "@/components/ui/ai";
import { uz } from "@/i18n/uz";
import { api, type LlmStatus } from "@/lib/api";

const t = uz.llm;

/** Configuration states whose detail names .env variables: useful to the administrator only. */
const CONFIG_STATES = new Set(["not_configured", "disabled"]);

/** `isAdmin`: show .env hints (e.g. which LLM_* variables are missing); other users see only the state. */
export function LlmStatusPanel({ isAdmin = false }: { isAdmin?: boolean }) {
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
          <p className="muted status-meta">
            {t.routing}: {t.routingModes[data.routing]} · {t.cloud}: {data.cloud_enabled ? t.cloudOn : t.cloudOff}
          </p>
          <ul className="status-list">
            {data.providers.map((p) => {
              const detail = isAdmin || !CONFIG_STATES.has(p.status) ? p.detail : null;
              return (
                <li key={p.name} data-testid={`llm-${p.name}`} data-state={p.status}>
                  <span className={`dot dot-${p.status === "ok" ? "ok" : p.status === "not_configured" || p.status === "disabled" ? "idle" : "error"}`} aria-hidden />
                  <span className="label">
                    {p.name} <ModelBadge locality={p.locality} />
                  </span>
                  <span className="state">{t.states[p.status]}</span>
                  {(p.model || detail) && <span className="note">{[p.model, detail].filter(Boolean).join(" — ")}</span>}
                </li>
              );
            })}
          </ul>
        </>
      )}
    </section>
  );
}
