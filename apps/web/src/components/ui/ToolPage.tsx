import Link from "next/link";
import type { ReactNode } from "react";

import { IconChevronLeft, IconEdit } from "@/components/ui/icons";
import { uz } from "@/i18n/uz";

/**
 * A tool opened from «Vositalar»: the way back, a title that asks for the input, then the tool itself.
 * `started`: there is a result on the page, so the title gives up its height to it. `wide`: tables and charts.
 *
 * With `composer` the page works like the chat: first the title, the text field and `children` (tiles, examples, lists)
 * under it; once started, the question and `result` on top and the same text field at the bottom of the screen.
 * The field keeps its place in the tree, so its text and the focus survive the move.
 */
export function ToolPage({
  title,
  intro,
  actions,
  started = false,
  wide = false,
  composer,
  asked,
  result,
  onRestart,
  children,
}: {
  title: string;
  intro?: ReactNode;
  /** right end of the top line, e.g. «Word hisobot» */
  actions?: ReactNode;
  started?: boolean;
  wide?: boolean;
  composer?: ReactNode;
  /** the question the result answers, shown like the user's message in the chat */
  asked?: string;
  result?: ReactNode;
  /** back to the start of this tool: shows «Boshidan» in the top line once started */
  onRestart?: () => void;
  /** the start of the tool; with `composer` it is shown only until started */
  children?: ReactNode;
}) {
  const docked = started && composer !== undefined;
  return (
    <main id="main" className="tool-page" data-started={started} data-wide={wide} data-docked={docked}>
      <div className="page-top">
        <Link href="/tools" className="page-back">
          <IconChevronLeft size={16} />
          {uz.shell.tools}
        </Link>
        {(actions || (docked && onRestart)) && (
          <div className="page-actions">
            {actions}
            {docked && onRestart && (
              <button type="button" className="ghost" data-testid="tool-restart" onClick={onRestart}>
                <IconEdit size={16} />
                {uz.shell.restart}
              </button>
            )}
          </div>
        )}
      </div>
      <header className="tool-head">
        <h1>{title}</h1>
        {intro && <p>{intro}</p>}
      </header>
      {docked && (
        <div className="tool-result">
          {asked && <p className="asked">{asked}</p>}
          {result}
        </div>
      )}
      {composer !== undefined && <div className="tool-dock">{composer}</div>}
      {!docked && children}
    </main>
  );
}
