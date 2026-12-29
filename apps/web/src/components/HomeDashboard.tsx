"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { AiMark } from "@/components/ui/ai";
import { IconCheck } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";
import { api } from "@/lib/api";
import { TOOL_GROUPS } from "@/lib/tools";

const h = uz.home;

/** The page for visitors. Somebody with a session goes straight to the chat. */
export function HomeDashboard() {
  const router = useRouter();
  const [guest, setGuest] = useState(false);

  useEffect(() => {
    let ignore = false;
    api
      .me()
      .then(() => !ignore && router.replace("/chat"))
      .catch(() => !ignore && setGuest(true));
    return () => {
      ignore = true;
    };
  }, [router]);

  if (!guest) return <main className="landing" aria-busy="true" />;

  return (
    <>
      <header className="landing-top">
        <span className="brand">
          <AiMark size="md" label={false} />
          <span className="brand-name">{uz.appName}</span>
        </span>
        <Link className="button secondary pill" href="/login">
          {uz.nav.login}
        </Link>
      </header>
      <main className="landing">
        <h1>{h.title}</h1>
        <p className="landing-lead">{h.lead}</p>
        <Link className="button pill landing-cta" href="/login">
          {h.ctaLogin}
        </Link>
        <figure className="landing-sample" aria-label={h.sample.label}>
          <span className="landing-tag">{h.sample.tag}</span>
          <p className="landing-question">{h.sample.question}</p>
          <p className="landing-steps">
            <IconCheck size={16} />
            {h.sample.steps}
          </p>
          <p className="landing-answer">
            {h.sample.answer}{" "}
            {[1, 2, 3].map((n) => (
              <span key={n} className="landing-cite">
                {n}
              </span>
            ))}
          </p>
        </figure>
        <div className="landing-tools">
          {TOOL_GROUPS.map((g) => (
            <section key={g.id} data-testid={`module-${g.id}`} aria-labelledby={`landing-${g.id}`}>
              <h2 id={`landing-${g.id}`}>{g.title}</h2>
              <ul>
                {g.tools.map((x) => (
                  <li key={x.href}>
                    {x.icon}
                    {x.name}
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
