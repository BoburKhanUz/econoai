"use client";

import { useRef, useState, type KeyboardEvent } from "react";

import { AppNav, PageState, useRequireUser } from "@/components/AppNav";
import { DeepResearchTab } from "@/components/research/DeepResearchTab";
import { MethodologyTab } from "@/components/research/MethodologyTab";
import { RecommendationsTab } from "@/components/research/RecommendationsTab";
import { TopicsTab } from "@/components/research/TopicsTab";
import { uz } from "@/i18n/uz";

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
  // Tabs render only after the user has loaded, so reading the hash here cannot cause a hydration mismatch.
  const [tab, setTab] = useState<TabId>(() =>
    typeof window === "undefined" ? "topics" : (TABS.find((x) => `#${x.hash}` === window.location.hash)?.id ?? "topics"),
  );
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  function select(id: TabId, focus = false) {
    setTab(id);
    const hash = TABS.find((x) => x.id === id)?.hash;
    if (hash) window.history.replaceState(null, "", `#${hash}`);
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
        <header>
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
