// Node module resolve hook: maps the "@/..." import alias (tsconfig paths) to src/*.ts for `node --test`.
import { pathToFileURL } from "node:url";

const SRC = new URL("../src/", import.meta.url);

export async function resolve(specifier, context, nextResolve) {
  if (specifier.startsWith("@/")) {
    return nextResolve(pathToFileURL(new URL(`${specifier.slice(2)}.ts`, SRC).pathname).href, context);
  }
  return nextResolve(specifier, context);
}
