"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";

import { PageState, useRequireUser } from "@/components/AppShell";
import { DeepResearchTool } from "@/components/research/DeepResearchTool";
import { MethodologyTool, type MethodologySeed } from "@/components/research/MethodologyTool";
import { RecommendationsTool } from "@/components/research/RecommendationsTool";
import { TopicsTool } from "@/components/research/TopicsTool";
import { getHash, getServerHash, setHash, subscribeHash } from "@/lib/hash";

/** The hash names the tool: /research#metodologiya; #chuqur/<id> is one deep research run. */
const TOOLS = { mavzu: "topics", metodologiya: "methodology", tavsiyalar: "recommendations", chuqur: "deep" } as const;

function parseHash(hash: string) {
  const [name, id] = hash.slice(1).split("/");
  const tool = Object.hasOwn(TOOLS, name) ? TOOLS[name as keyof typeof TOOLS] : "topics";
  return { tool, runId: tool === "deep" && id ? id : null };
}

export function ResearchApp() {
  const { user, failed } = useRequireUser();
  const hash = useSyncExternalStore(subscribeHash, getHash, getServerHash);
  const { tool, runId } = parseHash(hash);
  /** UX-1: a proposed topic handed over to the methodology question. */
  const [seed, setSeed] = useState<MethodologySeed | null>(null);

  // Another tool or run is another page: start at its top.
  const page = `${tool}/${runId ?? ""}`;
  const shown = useRef(page);
  useEffect(() => {
    if (shown.current === page) return;
    shown.current = page;
    window.scrollTo(0, 0);
  }, [page]);

  if (!user) return <PageState failed={failed} />;

  // All four stay mounted (an inactive one renders nothing), so a running stream and the results survive a switch.
  return (
    <>
      <TopicsTool
        active={tool === "topics"}
        onUseTopic={(text) => {
          setSeed((prev) => ({ text, n: (prev?.n ?? 0) + 1 }));
          setHash("metodologiya", true);
        }}
      />
      <MethodologyTool active={tool === "methodology"} seed={seed} />
      <RecommendationsTool active={tool === "recommendations"} />
      <DeepResearchTool active={tool === "deep"} runId={runId} />
    </>
  );
}
