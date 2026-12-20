// Registers alias-hooks.mjs (see README.md in this folder).
import { register } from "node:module";

register("./alias-hooks.mjs", import.meta.url);
