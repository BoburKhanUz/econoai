"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";

/** A button that opens a small list of actions; closes on Escape, on a click outside and after a choice. */
export function Menu({
  label,
  trigger,
  children,
  className = "",
  testId,
}: {
  /** spoken name of the button; leave out when `trigger` has its own text */
  label?: string;
  trigger: ReactNode;
  children: ReactNode;
  className?: string;
  testId?: string;
}) {
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement | null>(null);
  const button = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const outside = (e: PointerEvent) => {
      if (!root.current?.contains(e.target as Node)) setOpen(false);
    };
    window.addEventListener("pointerdown", outside);
    return () => window.removeEventListener("pointerdown", outside);
  }, [open]);

  return (
    <div
      ref={root}
      className={`menu ${className}`.trim()}
      onKeyDown={(e) => {
        if (e.key !== "Escape" || !open) return;
        e.stopPropagation();
        setOpen(false);
        button.current?.focus();
      }}
    >
      <button
        ref={button}
        type="button"
        className="menu-button"
        aria-expanded={open}
        aria-label={label}
        title={label}
        onClick={() => setOpen((v) => !v)}
        data-testid={testId}
      >
        {trigger}
      </button>
      {open && (
        <div
          className="menu-panel"
          onClick={(e) => {
            if ((e.target as Element).closest("a, button")) setOpen(false);
          }}
        >
          {children}
        </div>
      )}
    </div>
  );
}
