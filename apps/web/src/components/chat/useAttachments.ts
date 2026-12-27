"use client";

import { useEffect, useState } from "react";

import { uz } from "@/i18n/uz";
import { api, ApiError, type DocumentInfo } from "@/lib/api";
import {
  addDoc,
  docAttachment,
  docsBlock,
  isParsing,
  updateDoc,
  type Attachment,
  type DocAttachment,
} from "@/lib/attachments";

const POLL_MS = 3000;

/** What is attached to the next question. A dataset and documents replace each other; documents that the worker is
 * still parsing are polled until they are ready or failed. */
export function useAttachments() {
  const [dataset, setDataset] = useState<Attachment | null>(null);
  const [docs, setDocs] = useState<DocAttachment[]>([]);

  const parsing = docs
    .filter(isParsing)
    .map((d) => d.id)
    .join(",");
  useEffect(() => {
    if (!parsing) return;
    let ignore = false;
    const timer = setInterval(() => {
      for (const id of parsing.split(","))
        api
          .document(id)
          .then((d) => !ignore && setDocs((l) => updateDoc(l, d, Date.now())))
          .catch((e) => {
            // Deleted meanwhile; any other failure is tried again at the next tick.
            if (ignore || !(e instanceof ApiError) || e.status !== 404) return;
            setDocs((l) => l.map((x) => (x.id === id ? { ...x, status: "failed", error: uz.chat.docGone } : x)));
          });
    }, POLL_MS);
    return () => {
      ignore = true;
      clearInterval(timer);
    };
  }, [parsing]);

  return {
    dataset,
    docs,
    /** Reason the question must wait, if any. */
    block: docsBlock(docs),
    attachDataset(a: Attachment | null) {
      setDataset(a);
      setDocs([]);
    },
    attachDocs(list: DocAttachment[]) {
      setDocs(list);
      setDataset(null);
    },
    attachDoc(d: DocumentInfo) {
      setDocs((l) => addDoc(l, docAttachment(d, Date.now())));
      setDataset(null);
    },
    detachDoc(id: string) {
      setDocs((l) => l.filter((x) => x.id !== id));
    },
  };
}

export type Attachments = ReturnType<typeof useAttachments>;
