"use client";

import { useEffect, useState } from "react";

import { IconCheck, IconCopy, IconDocument, IconRefresh } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { answerText } from "@/lib/answerText";
import { api, ApiError } from "@/lib/api";
import { copyText } from "@/lib/copyText";
import { saveFile } from "@/lib/saveFile";
import type { UIMessage } from "@/lib/turnView";

const t = uz.chat;

/** Under a finished answer: copy it, get it as a Word file, have the last one written again. */
export function AnswerActions({ m, conversationId, onRewrite }: { m: UIMessage; conversationId: string | null; onRewrite?: () => void }) {
  const [copied, setCopied] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!copied) return;
    const timer = setTimeout(() => setCopied(false), 2500);
    return () => clearTimeout(timer);
  }, [copied]);

  const text = answerText(m);
  // The file is made from what is stored: a finished answer, or a computed result whose explanation broke off.
  const stored = m.id > 0 && conversationId !== null && (m.status === "complete" || !!m.analysis?.run?.result);

  async function copy() {
    setError(null);
    if (await copyText(text)) setCopied(true);
    else setError(t.copyFailed);
  }

  async function word() {
    if (!conversationId) return;
    setWorking(true);
    setError(null);
    try {
      saveFile(await api.conversationDocx(conversationId, m.id));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : t.loadError);
    } finally {
      setWorking(false);
    }
  }

  return (
    <>
      <div className="answer-actions" role="group" aria-label={t.answerActions}>
        {text && (
          <button type="button" className="ghost" onClick={copy} data-testid="answer-copy">
            {copied ? <IconCheck size={16} /> : <IconCopy size={16} />}
            <span role="status">{copied ? t.copied : t.copy}</span>
          </button>
        )}
        {stored && (
          <button type="button" className="ghost" onClick={word} disabled={working} title={t.wordHint} data-testid="answer-word">
            <IconDocument size={16} />
            {working ? t.wordReportWorking : t.word}
          </button>
        )}
        {onRewrite && (
          <button type="button" className="ghost" onClick={onRewrite} title={t.rewriteHint} data-testid="answer-rewrite">
            <IconRefresh size={16} />
            {t.rewrite}
          </button>
        )}
      </div>
      {error && (
        <p className="error msg-error" role="alert">
          {error}
        </p>
      )}
    </>
  );
}
