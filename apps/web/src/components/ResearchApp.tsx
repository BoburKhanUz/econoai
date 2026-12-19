"use client";

import { useRef, useSyncExternalStore, type KeyboardEvent } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { DeepResearchTab } from "@/components/research/DeepResearchTab";
import { MethodologyTab } from "@/components/research/MethodologyTab";
import { RecommendationsTab } from "@/components/research/RecommendationsTab";
import { TopicsTab } from "@/components/research/TopicsTab";
import { uz } from "@/i18n/uz";
import { getHash, getServerHash, setHash, subscribeHash } from "@/lib/hash";

const t = uz.research;

// The URL hash names the open tab, so a tab can be linked to (/research#metodologiya).
const TABS = [
  { id: "topics", hash: "mavzu", label: t.tabs.topics },
  { id: "methodology", hash: "metodologiya", label: t.tabs.methodology },
  { id: "recommendations", hash: "tavsiyalar", label: t.tabs.recommendations },
  { id: "deep", hash: "chuqur", label: t.tabs.deep },
] as const;
type TabId = (typeof TABS)[number]["id"];

export function ResearchApp() {
  const { user, failed } = useRequireUser();
  // The open tab follows the URL hash (an external store), so the sidebar links to #metodologiya / #tavsiyalar
  // switch tabs too; the server snapshot is "" and the client value is applied after hydration.
  const hash = useSyncExternalStore(subscribeHash, getHash, getServerHash);
  const tab: TabId = TABS.find((x) => `#${x.hash}` === hash)?.id ?? "topics";
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  function select(id: TabId, focus = false) {
    const next = TABS.find((x) => x.id === id)?.hash;
    if (next) setHash(next);
    if (focus) tabRefs.current[id]?.focus();
  }

  function onKey(e: KeyboardEvent<HTMLDivElement>) {
    const i = TABS.findIndex((x) => x.id === tab);
    let j: number | null = null;
    if (e.key === "ArrowRight") j = (i + 1) % TABS.length;
    else if (e.key === "ArrowLeft") j = (i - 1 + TABS.length) % TABS.length;
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = TABS.length - 1;
    if (j === null) return;
    e.preventDefault();
    select(TABS[j].id, true);
  }

  if (!user) return <PageState failed={failed} />;

  return (
    <>
      <AppNav user={user} />
      <main className="container wide">
        <header className="page-header">
          <p className="eyebrow">{uz.shell.moduleBoth}</p>
          <h1>{t.title}</h1>
          <p className="muted">{t.intro}</p>
        </header>
        <div className="tabs" role="tablist" aria-label={t.tabsLabel} onKeyDown={onKey}>
          {TABS.map((x) => (
            <button
              key={x.id}
              ref={(el) => {
                tabRefs.current[x.id] = el;
              }}
              type="button"
              role="tab"
              id={`tab-${x.id}`}
              aria-selected={tab === x.id}
              aria-controls={`panel-${x.id}`}
              tabIndex={tab === x.id ? 0 : -1}
              className={tab === x.id ? "tab active" : "tab"}
              onClick={() => select(x.id)}
              data-testid={`tab-${x.id}`}
            >
              {x.label}
            </button>
          ))}
        </div>
        {/* All panels stay mounted so a running stream and the results survive a tab switch. */}
        <div role="tabpanel" id="panel-topics" aria-labelledby="tab-topics" hidden={tab !== "topics"}>
          <TopicsTab />
        </div>
        <div role="tabpanel" id="panel-methodology" aria-labelledby="tab-methodology" hidden={tab !== "methodology"}>
          <MethodologyTab />
        </div>
        <div role="tabpanel" id="panel-recommendations" aria-labelledby="tab-recommendations" hidden={tab !== "recommendations"}>
          <RecommendationsTab />
        </div>
        <div role="tabpanel" id="panel-deep" aria-labelledby="tab-deep" hidden={tab !== "deep"}>
          <DeepResearchTab active={tab === "deep"} />
        </div>
      </main>
    </>
  );
}
