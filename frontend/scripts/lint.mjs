import fs from "node:fs";
import path from "node:path";
import { transform } from "esbuild";

const SRC_DIR = path.resolve("src");

function collectFiles(dir) {
  const out = [];
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) out.push(...collectFiles(full));
    else if (/\.(js|jsx|mjs)$/.test(entry.name)) out.push(full);
  }
  return out;
}

const DISALLOWED_PATTERNS = [
  { re: /\beval\s*\(/, msg: "Avoid eval()" },
  { re: /\bnew\s+Function\s*\(/, msg: "Avoid new Function()" },
  { re: /dangerouslySetInnerHTML/, msg: "Avoid dangerouslySetInnerHTML" },
  { re: /\bconsole\.log\s*\(/, msg: "Remove debug console.log()" },
];

let errors = 0;
const files = collectFiles(SRC_DIR);

for (const file of files) {
  const code = fs.readFileSync(file, "utf8");
  const rel = path.relative(process.cwd(), file);

  for (const { re, msg } of DISALLOWED_PATTERNS) {
    if (re.test(code)) {
      console.error(`${rel}: ${msg}`);
      errors += 1;
    }
  }

  try {
    await transform(code, {
      loader: file.endsWith(".jsx") ? "jsx" : "js",
      sourcefile: rel,
      jsx: "automatic",
    });
  } catch (err) {
    console.error(`${rel}: Syntax/JSX error — ${err.message}`);
    errors += 1;
  }
}

if (errors > 0) {
  console.error(`Frontend lint failed with ${errors} issue(s).`);
  process.exit(1);
}

console.log(`Frontend lint passed (${files.length} files checked).`);
