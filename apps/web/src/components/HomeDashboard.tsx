"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import { AppNav } from "@/components/AppNav";
import { AttachData, AttachmentChip, type Attachment } from "@/components/chat/AttachData";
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
  IconSend,
  IconSparkle,
} from "@/components/ui/icons";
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

/** Signed-in home: one text field. The question (and the attached dataset) opens the chat and is sent there. */
function AskBox() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [attachment, setAttachment] = useState<Attachment | null>(null);
  const ref = useRef<HTMLTextAreaElement | null>(null);

  function go(e?: FormEvent) {
    e?.preventDefault();
    const text = q.trim();
    if (!text) return;
    const params = new URLSearchParams({ q: text });
    if (attachment) params.set("d", attachment.id);
    router.push(`/chat?${params.toString()}`);
  }

  return (
    <section className="ask-card" aria-labelledby="ask-title" data-testid="home-ask">
      <h2 id="ask-title">
        <AiMark label={false} />
        {h.askTitle}
      </h2>
      <p className="muted">{h.askIntro}</p>
      <form className="composer composer-rich ask-composer" onSubmit={go}>
        {attachment && <AttachmentChip a={attachment} onRemove={() => setAttachment(null)} />}
        <textarea
          ref={ref}
          value={q}
          onChange={(e) => setQ(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) go(e);
          }}
          placeholder={attachment ? uz.chat.placeholderData(attachment.title) : h.askPlaceholder}
          aria-label={h.askTitle}
          aria-describedby="ask-shortcut"
          rows={2}
          maxLength={2000}
          data-testid="home-ask-input"
        />
        <div className="composer-bar">
          <AttachData
            confidential={false}
            onAttach={(a) => {
              setAttachment(a);
              ref.current?.focus();
            }}
          />
          <span id="ask-shortcut" className="muted small ask-shortcut">
            {h.askShortcut}
          </span>
          <button type="submit" className="ai-action" disabled={!q.trim()} data-testid="home-ask-send">
            <IconSend size={16} />
            {h.askSubmit}
          </button>
        </div>
      </form>
    </section>
  );
}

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
        {/* signed in: the text field comes first (chat-first, ADR-027); the overview stays below */}
        {user && <AskBox />}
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

        {user && <h2 className="section-title tools-title">{h.toolsTitle}</h2>}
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

      </main>
    </>
  );
}
