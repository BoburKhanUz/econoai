import { StatusPanel } from "@/components/StatusPanel";
import { WorkerCheck } from "@/components/WorkerCheck";
import { uz } from "@/i18n/uz";

export default function Home() {
  return (
    <main className="container">
      <header className="hero">
        <h1>{uz.appName}</h1>
        <p>{uz.tagline}</p>
      </header>
      <StatusPanel />
      <WorkerCheck />
      <footer className="muted">{uz.footer}</footer>
    </main>
  );
}
