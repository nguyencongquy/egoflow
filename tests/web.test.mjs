// Keep "node --test tests/*.mjs" working when suites are added under tests/web/.
import { readdirSync } from "node:fs";

const folder = new URL("./web/", import.meta.url);
const suites = readdirSync(folder).filter(name => /^test_.*\.mjs$/.test(name)).sort();
if (!suites.length) throw new Error("No JavaScript test suites found in tests/web/");
for (const suite of suites) await import(new URL(suite, folder));
