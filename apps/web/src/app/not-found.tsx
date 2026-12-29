import Link from "next/link";

import { AiMark } from "@/components/ui/ai";
import { uz } from "@/i18n/uz";

const s = uz.shell;

/** Any address that is not a page. */
export default function NotFound() {
  return (
    <main className="not-found">
      <AiMark size="md" label={false} />
      <h1>{s.notFoundTitle}</h1>
      <p className="muted">{s.notFound}</p>
      <Link href="/chat" className="button">
        {s.notFoundBack}
      </Link>
    </main>
  );
}
