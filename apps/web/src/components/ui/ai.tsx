// Shared visual vocabulary for AI text vs computed results (project rule: the program computes, the AI explains).
import type { ReactNode } from "react";

import { IconAlert, IconCheck, IconCloud, IconInfo, IconLock, IconQuestion, IconSigma, IconSparkle } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import type { Locality } from "@/lib/api";

/** Small gradient badge marking text written by a language model. */
export function AiMark({ size = "sm", label = true }: { size?: "sm" | "md" | "lg"; label?: boolean }) {
  return (
    <span className={`ai-mark ai-mark-${size}`} title={label ? uz.ai.aiText : undefined}>
      <IconSparkle size={size === "lg" ? 26 : size === "md" ? 18 : 13} />
      {label && <span className="sr-only">{uz.ai.aiText}</span>}
    </span>
  );
}

/** Lokal / Bulut chip with an icon, so locality is never carried by colour alone. */
export function ModelBadge({ locality, testId }: { locality: Locality; testId?: string }) {
  const local = locality === "local";
  return (
    <span
      className={`badge badge-${locality} model-badge`}
      title={local ? uz.ai.localHint : uz.ai.cloudHint}
      data-testid={testId}
    >
      {local ? <IconLock size={12} /> : <IconCloud size={12} />}
      {local ? uz.llm.local : uz.llm.cloudLabel}
    </span>
  );
}

/** Animated dots while a stream is running; motion is dropped under prefers-reduced-motion. */
export function StreamingDots({ label = uz.ai.streaming }: { label?: string }) {
  return (
    <span className="streaming" role="status">
      <span className="streaming-dots" aria-hidden="true">
        <span />
        <span />
        <span />
      </span>
      <span className="streaming-label">{label}</span>
    </span>
  );
}

/** Blinking caret appended to text that is still streaming. */
export function Caret() {
  return <span className="caret" aria-hidden="true" />;
}

export type CheckKind = "ok" | "warn" | "unverified" | "info";

const CHECK_ICON: Record<CheckKind, ReactNode> = {
  ok: <IconCheck size={14} />,
  warn: <IconAlert size={14} />,
  unverified: <IconQuestion size={14} />,
  info: <IconInfo size={14} />,
};

/** Verification result line: icon + text, never colour alone. */
export function CheckChip({
  kind,
  children,
  role,
  testId,
}: {
  kind: CheckKind;
  children: ReactNode;
  role?: "alert" | "status";
  testId?: string;
}) {
  return (
    <p className={`check-chip check-${kind}`} role={role} data-testid={testId}>
      <span className="check-icon">{CHECK_ICON[kind]}</span>
      <span>{children}</span>
    </p>
  );
}

/** Privacy / local-only notice as an info callout. */
export function PrivacyNotice({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <p className={`callout callout-privacy ${className}`.trim()} role="note">
      <span className="callout-icon">
        <IconLock size={16} />
      </span>
      <span>{children}</span>
    </p>
  );
}

/** Header strip of a computed (program-made) result block. */
export function ComputedLabel({ children }: { children?: ReactNode }) {
  return (
    <p className="computed-label">
      <span className="computed-icon">
        <IconSigma size={13} />
      </span>
      <span className="computed-title">{uz.ai.computed}</span>
      <span className="computed-by">· {children ?? uz.ai.computedBy}</span>
    </p>
  );
}

/** Model line of an AI card: locality chip, provider · model and optional latency. */
export function ModelLine({
  locality,
  text,
  children,
}: {
  locality: Locality | null;
  text?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <p className="msg-meta model-line">
      {locality && <ModelBadge locality={locality} />}
      {text && <span>{text}</span>}
      {children}
    </p>
  );
}
