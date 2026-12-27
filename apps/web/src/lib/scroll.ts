// Scrolls an element into view; smooth only when the user has not asked for reduced motion.
export function scrollIntoViewGently(el: Element | null, block: ScrollLogicalPosition = "start"): void {
  if (!el) return;
  const reduce = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  el.scrollIntoView({ block, behavior: reduce ? "auto" : "smooth" });
}

/** Moves the focus to a citation's target (opening the <details> it is folded in) and brings it into view. */
export function focusTarget(id: string): void {
  const el = document.getElementById(id);
  if (!el) return;
  const details = el.closest("details");
  if (details) details.open = true;
  el.focus({ preventScroll: true });
  scrollIntoViewGently(el, "center");
}
