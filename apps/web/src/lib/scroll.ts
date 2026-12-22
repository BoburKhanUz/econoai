// Scrolls an element into view; smooth only when the user has not asked for reduced motion.
export function scrollIntoViewGently(el: Element | null, block: ScrollLogicalPosition = "start"): void {
  if (!el) return;
  const reduce = typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  el.scrollIntoView({ block, behavior: reduce ? "auto" : "smooth" });
}
