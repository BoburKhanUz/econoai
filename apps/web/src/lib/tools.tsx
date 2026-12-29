// The tools behind «Vositalar», grouped by the two modules of the project (CLAUDE.md "Qat’iy doira").
import type { ReactNode } from "react";

import {
  IconBulb,
  IconChart,
  IconCompass,
  IconDocument,
  IconFlask,
  IconLayers,
  IconSearch,
} from "@/components/ui/icons";
import { uz } from "@/i18n/uz";

const s = uz.shell;
const d = uz.home.tools;

export interface Tool {
  href: string;
  name: string;
  desc: string;
  icon: ReactNode;
}

export const TOOL_GROUPS: { id: "a" | "b"; title: string; tools: Tool[] }[] = [
  {
    id: "a",
    title: s.moduleA,
    tools: [
      { href: "/research#mavzu", name: s.topics, desc: d.research, icon: <IconCompass size={22} /> },
      { href: "/search", name: s.search, desc: d.search, icon: <IconSearch size={22} /> },
      { href: "/documents", name: s.documents, desc: d.documents, icon: <IconDocument size={22} /> },
      { href: "/research#chuqur", name: s.deepResearch, desc: d.deep, icon: <IconLayers size={22} /> },
    ],
  },
  {
    id: "b",
    title: s.moduleB,
    tools: [
      { href: "/analysis", name: s.analysis, desc: d.analysis, icon: <IconChart size={22} /> },
      { href: "/research#metodologiya", name: s.hypotheses, desc: d.hypotheses, icon: <IconFlask size={22} /> },
      { href: "/research#tavsiyalar", name: s.recommendations, desc: d.recommendations, icon: <IconBulb size={22} /> },
    ],
  },
];

/** Pages that belong to a tool: «Vositalar» is the current item of the sidebar on them. */
export const TOOL_PATHS = ["/tools", "/research", "/search", "/documents", "/analysis"];
