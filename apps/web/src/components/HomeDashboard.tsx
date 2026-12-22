"use client";

import Link from "next/link";
import { useEffect, useState, type ReactNode } from "react";

import { AppNav } from "@/components/AppNav";
import { LlmStatusPanel } from "@/components/LlmStatusPanel";
import { StatusPanel } from "@/components/StatusPanel";
import { AiMark, ComputedLabel } from "@/components/ui/ai";
import {
  IconArrowRight,
  IconBulb,
  IconChart,
  IconCompass,
  IconDocument,
  IconFlask,
  IconLibrary,
  IconSearch,
  IconSparkle,
} from "@/components/ui/icons";
import { WorkerCheck } from "@/components/WorkerCheck";
import { uz } from "@/i18n/uz";
import { api, type User } from "@/lib/api";

const h = uz.home;
const s = uz.shell;

interface Tool {
  href: string;
  name: string;
  desc: string;
  icon: ReactNode;
}

const MODULES: { id: "a" | "b"; letter: string; title: string; desc: string; tools: Tool[] }[] = [
  {
    id: "a",
    letter: "A",
    title: s.moduleA,
    desc: h.moduleA,
    tools: [
      { href: "/research#mavzu", name: s.researchAssistant, desc: h.tools.research, icon: <IconCompass size={20} /> },
      { href: "/search", name: s.search, desc: h.tools.search, icon: <IconSearch size={20} /> },
      { href: "/documents", name: s.documents, desc: h.tools.documents, icon: <IconDocument size={20} /> },
      { href: "/reports", name: s.reports, desc: h.tools.reports, icon: <IconLibrary size={20} /> },
    ],
  },
  {
    id: "b",
    letter: "B",
    title: s.moduleB,
    desc: h.moduleB,
    tools: [
      { href: "/analysis", name: s.analysis, desc: h.tools.analysis, icon: <IconChart size={20} /> },
      { href: "/research#metodologiya", name: s.hypotheses, desc: h.tools.hypotheses, icon: <IconFlask size={20} /> },
      { href: "/research#tavsiyalar", name: s.recommendations, desc: h.tools.recommendations, icon: <IconBulb size={20} /> },
    ],
  },
];

/** Public home: module overview and system status. The session is optional here (no redirect); the LLM panel
 * and the worker check are shown only after login. */
export function HomeDashboard() {
  const [user, setUser] = useState<User | null>(null);
  const [userLoading, setUserLoading] = useState(true);

  useEffect(() => {
    let ignore = false;
    api
      .me()
      .then((u) => !ignore && setUser(u))
      .catch(() => undefined)
      .finally(() => !ignore && setUserLoading(false));
    return () => {
      ignore = true;
    };
  }, []);

  return (
    <>
      <AppNav user={user} userLoading={userLoading} />
      <main className="dashboard">
        <section className="hero-card" aria-labelledby="home-title">
          <div>
            <span className="motto">
              <AiMark label={false} />
              {h.motto}
            </span>
            <h1 id="home-title">{uz.appName}</h1>
            <p className="hero-sub">{h.eyebrow}</p>
            <p className="lead">{h.lead}</p>
            <nav className="hero-actions" aria-label={uz.nav.home}>
              <Link className="button ai-action" href="/chat">
                <IconSparkle size={16} />
                {h.ctaChat}
              </Link>
              {!userLoading && !user && (
                <Link className="button secondary" href="/login">
                  {h.ctaLogin}
                </Link>
              )}
            </nav>
          </div>
          <aside className="principle" aria-label={h.principleTitle}>
            <p className="principle-title">{h.principleTitle}</p>
            <div className="computed">
              <ComputedLabel />
              <p>{h.principleComputed}</p>
            </div>
            <div className="interpretation">
              <p className="ai-head">
                <AiMark label={false} />
                {uz.ai.aiText}
              </p>
              <p>{h.principleAi}</p>
            </div>
          </aside>
        </section>

        <div className="modules">
          {MODULES.map((m) => (
            <section key={m.id} className="card module-card" aria-labelledby={`module-${m.id}`} data-testid={`module-${m.id}`}>
              <header className="module-head">
                <span className="module-badge" aria-hidden="true">
                  {m.letter}
                </span>
                <div>
                  <h2 id={`module-${m.id}`}>
                    <span className="sr-only">{m.letter}. </span>
                    {m.title}
                  </h2>
                  <p>{m.desc}</p>
                </div>
              </header>
              <ul className="tool-list" aria-label={h.toolsLabel(m.title)}>
                {m.tools.map((tool) => (
                  <li key={tool.href}>
                    <Link className="tool-link" href={tool.href}>
                      <span className="tool-icon">{tool.icon}</span>
                      <span className="tool-text">
                        <span className="tool-name">{tool.name}</span>
                        <span className="tool-desc">{tool.desc}</span>
                      </span>
                      <IconArrowRight size={16} className="icon tool-arrow" />
                    </Link>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>

        <section aria-labelledby="system-title" className="tab-body">
          <div className="section-title">
            <h2 id="system-title">{h.systemTitle}</h2>
            <p className="muted">{user || userLoading ? h.systemIntro : h.systemIntroAnon}</p>
          </div>
          <div className="system-grid">
            <StatusPanel />
            {/* LLM status and the worker check need a session (QA-1); anonymous visitors see component states only,
                and the right column says where the rest is instead of staying empty. */}
            {user && (
              <div className="system-side">
                <LlmStatusPanel />
                <WorkerCheck />
              </div>
            )}
            {!userLoading && !user && (
              <section className="card" aria-labelledby="system-more-title" data-testid="system-login-hint">
                <h3 id="system-more-title">{h.systemMoreTitle}</h3>
                <p className="muted">{h.systemMoreText}</p>
                <Link className="button secondary" href="/login">
                  {h.ctaLogin}
                </Link>
              </section>
            )}
          </div>
        </section>
        <footer className="site-footer">{uz.footer}</footer>
      </main>
    </>
  );
}
