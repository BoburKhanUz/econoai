import Link from "next/link";

import { LlmStatusPanel } from "@/components/LlmStatusPanel";
import { StatusPanel } from "@/components/StatusPanel";
import { WorkerCheck } from "@/components/WorkerCheck";
import { uz } from "@/i18n/uz";

export default function Home() {
  return (
    <main className="container">
      <header className="hero">
        <h1>{uz.appName}</h1>
        <p>{uz.tagline}</p>
        <nav className="nav">
          <Link className="button" href="/chat">
            {uz.nav.chat}
          </Link>
          <Link href="/search">{uz.nav.search}</Link>
          <Link href="/research">{uz.nav.research}</Link>
          <Link href="/documents">{uz.nav.documents}</Link>
          <Link href="/analysis">{uz.nav.analysis}</Link>
          <Link href="/reports">{uz.nav.reports}</Link>
          <Link href="/login">{uz.nav.login}</Link>
        </nav>
      </header>
      <StatusPanel />
      <LlmStatusPanel />
      <WorkerCheck />
      <footer className="muted">{uz.footer}</footer>
    </main>
  );
}
