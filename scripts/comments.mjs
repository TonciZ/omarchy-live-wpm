#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";

const BASELINE = ".comment-baseline.json";
const LANGS = {
  js: "js",
  mjs: "js",
  cjs: "js",
  jsx: "js",
  ts: "js",
  tsx: "js",
  mts: "js",
  cts: "js",
  qml: "js",
  kt: "kt",
  kts: "kt",
  java: "kt",
  css: "css",
  html: "html",
  py: "py",
  sh: "sh",
  ps1: "ps",
  psm1: "ps",
};
const ALWAYS_EXCLUDED =
  /(^|\/)(node_modules|dist|build|vendor|third_party|migrations|\.claude|\.planning)\/|\.min\.|worker-configuration\.d\.ts$|(^|\/)comments\.mjs$/;
const DIRECTIVE =
  /^(?:\/\/+|\/\*+|#+|<!--|<#)\s*(?:eslint|biome-ignore|prettier-ignore|stylelint|oxlint|@ts-|@vite-ignore|webpack|[#@]__|c8 |v8 |istanbul|noqa|type: ?ignore|pylint|shellcheck|ktlint|detekt|noinspection|@refresh|@jsx|@vitest|globals? |sourceMappingURL|[#@] ?source|-\*-|requires -|\[if |<!\[endif|<reference|<amd)/i;
const LEGAL =
  /^\/\*!|^#!|@license|@preserve|copyright|\(c\) ?\d{4}|spdx-license|licensed under/i;
const JSDOC_TYPE =
  /@(?:type|typedef|param|returns?|template|satisfies|import|callback|property)\b[^\n]*\{/;

const readJson = (file, fallback) =>
  fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, "utf8")) : fallback;
const extOf = (file) => path.extname(file).slice(1).toLowerCase();

function loadTypeScript() {
  for (const from of [
    process.env.COMMENTS_TS,
    path.join(process.cwd(), "package.json"),
  ]) {
    if (!from) continue;
    try {
      const ts = createRequire(from)("typescript");
      if (ts.createSourceFile) return ts;
    } catch {}
  }
  return null;
}
const ts = loadTypeScript();

function scriptKind(file) {
  const ext = extOf(file);
  if (ext === "ts" || ext === "mts" || ext === "cts") return ts.ScriptKind.TS;
  if (ext === "tsx") return ts.ScriptKind.TSX;
  return ts.ScriptKind.JSX;
}

function parsedComments(text, file) {
  const source = ts.createSourceFile(
    file,
    text,
    ts.ScriptTarget.Latest,
    true,
    scriptKind(file),
  );
  const found = [];
  const visit = (node) => {
    if (node.kind === ts.SyntaxKind.JsxText) return;
    if (
      node.kind >= ts.SyntaxKind.FirstJSDocNode &&
      node.kind <= ts.SyntaxKind.LastJSDocNode
    )
      return;
    const children = node.getChildren(source);
    if (children.length) return children.forEach(visit);
    const from = node.getFullStart();
    const trivia = text.slice(from, node.getStart(source, false));
    const here = [...trivia.matchAll(/\/\/[^\r\n]*|\/\*[\s\S]*?\*\//g)].map(
      (m) => ({
        start: from + m.index,
        end: from + m.index + m[0].length,
      }),
    );
    const parent = node.parent;
    if (
      here.length === 1 &&
      parent &&
      ts.isJsxExpression(parent) &&
      !parent.expression
    ) {
      here[0].cutStart = parent.getStart(source);
      here[0].cutEnd = parent.getEnd();
    }
    found.push(...here);
  };
  visit(source);
  return found;
}

function scannedComments(s, lang) {
  const found = [];
  let i = 0;
  let last = -1;
  const js = lang === "js";
  const kt = lang === "kt";
  const regexAllowed = () => {
    if (last < 0) return true;
    if (/[(,=:[!&|?{};+\-*%<>~^]/.test(s[last]) || s[last] === "}") return true;
    return /(?:^|[^\w$.])(?:return|typeof|case|in|of|delete|void|throw|new|else|do|await|yield)$/.test(
      s.slice(Math.max(0, last - 12), last + 1),
    );
  };
  const quoted = (q) => {
    i++;
    while (i < s.length && s[i] !== q && s[i] !== "\n") {
      if (s[i] === "\\") i += 2;
      else if (kt && s[i] === "$" && s[i + 1] === "{") {
        i += 2;
        code(true);
      } else i++;
    }
    i++;
  };
  const until = (close) => {
    while (i < s.length && !s.startsWith(close, i)) {
      if (js && s[i] === "\\") i += 2;
      else if (s[i] === "$" && s[i + 1] === "{") {
        i += 2;
        code(true);
      } else i++;
    }
    i += close.length;
  };
  const regex = () => {
    i++;
    let set = false;
    while (i < s.length && s[i] !== "\n" && (set || s[i] !== "/")) {
      if (s[i] === "\\") i++;
      else if (s[i] === "[") set = true;
      else if (s[i] === "]") set = false;
      i++;
    }
    i++;
  };
  function code(inTemplate) {
    let depth = 0;
    while (i < s.length) {
      const c = s[i];
      const start = i;
      if (c === "/" && s[i + 1] === "/" && lang !== "css") {
        while (i < s.length && s[i] !== "\n" && s[i] !== "\r") i++;
        found.push({ start, end: i });
        continue;
      }
      if (c === "/" && s[i + 1] === "*") {
        let level = 1;
        i += 2;
        while (i < s.length && level) {
          if (s.startsWith("*/", i)) {
            level--;
            i += 2;
          } else if (kt && s.startsWith("/*", i)) {
            level++;
            i += 2;
          } else i++;
        }
        found.push({ start, end: i });
        continue;
      }
      if (kt && s.startsWith('"""', i)) {
        i += 3;
        until('"""');
        last = i - 1;
        continue;
      }
      if (c === '"' || c === "'") {
        quoted(c);
        last = i - 1;
        continue;
      }
      if (js && c === "`") {
        i++;
        until("`");
        last = i - 1;
        continue;
      }
      if (js && c === "/" && regexAllowed()) {
        regex();
        last = i - 1;
        continue;
      }
      if (c === "{") depth++;
      if (c === "}") {
        if (inTemplate && depth === 0) {
          i++;
          return;
        }
        depth--;
      }
      if (!/\s/.test(c)) last = i;
      i++;
    }
  }
  code(false);
  return found;
}

function hashComments(s, lang) {
  const found = [];
  const patterns = {
    py: /[rbfu]{0,2}("""|''')[\s\S]*?\1|"(?:\\[\s\S]|[^"\\\n])*"|'(?:\\[\s\S]|[^'\\\n])*'|#[^\r\n]*/gi,
    sh: /<<-?\s*(['"]?)(\w+)\1[^\n]*\n[\s\S]*?\n\s*\2(?=\r?\n|$)|\\[\s\S]|"(?:\\[\s\S]|[^"\\])*"|'[^']*'|(?<![^\s;(|&])#[^\r\n]*/g,
    ps: /@"\r?\n[\s\S]*?\n"@|@'\r?\n[\s\S]*?\n'@|<#[\s\S]*?#>|`[\s\S]|"(?:`[\s\S]|""|[^"`])*"|'(?:''|[^'])*'|(?<![^\s;({|])#[^\r\n]*/g,
  };
  for (const m of s.matchAll(patterns[lang])) {
    if (m[0][0] === "#" || m[0].startsWith("<#"))
      found.push({ start: m.index, end: m.index + m[0].length });
  }
  return found;
}

function htmlComments(s, file) {
  const found = [];
  const blocks =
    /<!--[\s\S]*?-->|<(script|style)\b([^>]*)>([\s\S]*?)<\/\1\s*>/gi;
  for (const m of s.matchAll(blocks)) {
    if (!m[1]) {
      found.push({ start: m.index, end: m.index + m[0].length });
      continue;
    }
    const script = m[1].toLowerCase() === "script";
    if (
      script &&
      /\btype\s*=\s*["']?(?!module|text\/javascript|application\/javascript)/i.test(
        m[2],
      )
    )
      continue;
    const offset =
      m.index + m[0].indexOf(">", m[1].length + 1 + m[2].length) + 1;
    for (const c of rawComments(m[3], script ? `${file}.js` : `${file}.css`)) {
      found.push({ start: c.start + offset, end: c.end + offset });
    }
  }
  return found;
}

function rawComments(text, file) {
  const ext = extOf(file);
  const lang = LANGS[ext];
  if (lang === "html") return htmlComments(text, file);
  if (lang === "py" || lang === "sh" || lang === "ps")
    return hashComments(text, lang);
  if (lang === "js" && ts && ext !== "qml") return parsedComments(text, file);
  return scannedComments(text, lang);
}

export function commentsIn(text, file, checkJs = false) {
  const typed =
    /^(js|mjs|cjs|jsx)$/.test(extOf(file)) &&
    (checkJs || /@ts-check/.test(text));
  const lineAt = (pos) => text.slice(0, pos).split("\n").length;
  const kept = rawComments(text, file)
    .sort((a, b) => a.start - b.start)
    .map((c) => ({ ...c, body: text.slice(c.start, c.end) }))
    .filter(
      (c) =>
        !DIRECTIVE.test(c.body) &&
        !LEGAL.test(c.body) &&
        !(typed && JSDOC_TYPE.test(c.body)),
    );
  const groups = [];
  for (const c of kept) {
    const alone = /(^|\n)[ \t]*$/.test(text.slice(0, c.cutStart ?? c.start));
    const prev = groups.at(-1);
    const between = prev && text.slice(prev.parts.at(-1).end, c.start);
    const lineStyle = /^(\/\/|#)/.test(c.body);
    if (
      prev &&
      alone &&
      prev.alone &&
      lineStyle &&
      prev.lineStyle &&
      /^\r?\n[ \t]*$/.test(between)
    ) {
      prev.parts.push(c);
      prev.endLine = lineAt(c.end);
    } else {
      groups.push({
        alone,
        lineStyle,
        line: lineAt(c.start),
        endLine: lineAt(c.end),
        parts: [c],
      });
    }
  }
  return groups.map((g) => ({
    ...g,
    body: g.parts.map((p) => p.body).join("\n"),
    lines: g.endLine - g.line + 1,
  }));
}

export function removeComments(text, groups) {
  let out = text;
  const parts = groups
    .flatMap((g) => g.parts)
    .sort((a, b) => b.start - a.start);
  for (const p of parts) {
    let start = p.cutStart ?? p.start;
    let end = p.cutEnd ?? p.end;
    const lineStart = out.lastIndexOf("\n", start - 1) + 1;
    const newline = out.indexOf("\n", end);
    const lineEnd = newline < 0 ? out.length : newline;
    const before = out.slice(lineStart, start);
    const after = out.slice(end, lineEnd);
    if (!before.trim() && !after.trim()) {
      start = lineStart;
      end = newline < 0 ? out.length : newline + 1;
      const blankBefore =
        start === 0 ||
        /\n[ \t]*\r?\n$/.test(out.slice(0, start)) ||
        /[{([]\r?\n$/.test(out.slice(0, start));
      const blankAfter = /^[ \t]*\r?\n/.exec(out.slice(end));
      if (blankBefore && blankAfter) end += blankAfter[0].length;
    } else if (!after.trim()) {
      start = lineStart + before.trimEnd().length;
    } else if (/\s$/.test(before) || !before) {
      end += /^[ \t]*/.exec(after)[0].length;
    } else if (/[\w$]$/.test(before) && /^[\w$]/.test(after)) {
      out = `${out.slice(0, start)} ${out.slice(end)}`;
      continue;
    }
    out = out.slice(0, start) + out.slice(end);
  }
  return out;
}

const emitted = (text, file) =>
  ts
    .transpileModule(text, {
      fileName: file.replace(/\.(js|mjs|cjs)$/, ".jsx"),
      compilerOptions: {
        removeComments: true,
        target: 99,
        module: 99,
        jsx: 2,
        allowJs: true,
        verbatimModuleSyntax: true,
      },
    })
    .outputText.replace(/\s+/g, "");

export function assertSameCode(before, after, file, removed) {
  if (
    ts &&
    LANGS[extOf(file)] === "js" &&
    extOf(file) !== "qml" &&
    !/\.d\.[mc]?ts$/.test(file) &&
    emitted(before, file) !== emitted(after, file)
  ) {
    throw new Error(`${file}: code changed while deleting comments`);
  }
  const left = rawComments(after, file).length;
  const expected =
    rawComments(before, file).length - removed.flatMap((g) => g.parts).length;
  if (left !== expected)
    throw new Error(`${file}: ${left} comments left, expected ${expected}`);
}

export function scan() {
  const { exclude = [], checkJs = false } = readJson(BASELINE, {});
  return execFileSync("git", ["ls-files", "-z"], {
    encoding: "utf8",
    maxBuffer: 1 << 28,
  })
    .split("\0")
    .filter(
      (f) =>
        f &&
        LANGS[extOf(f)] &&
        !ALWAYS_EXCLUDED.test(f) &&
        !exclude.some((e) => f.startsWith(e)) &&
        fs.existsSync(f),
    )
    .map((file) => {
      const text = fs.readFileSync(file, "utf8");
      return { file, text, comments: commentsIn(text, file, checkJs) };
    });
}

function countLines() {
  const counts = {};
  for (const { file, comments } of scan()) {
    const total = comments.reduce((n, c) => n + c.lines, 0);
    if (total) counts[file] = total;
  }
  return counts;
}

function writeBaseline(counts) {
  const current = readJson(BASELINE, {});
  fs.writeFileSync(
    BASELINE,
    `${JSON.stringify({ ...current, counts }, null, 2)}\n`,
  );
}

const commands = {
  check() {
    const allowed = readJson(BASELINE, {}).counts ?? {};
    const counts = countLines();
    const worse = Object.entries(counts).filter(
      ([file, n]) => n > (allowed[file] ?? 0),
    );
    for (const [file, n] of worse)
      console.error(
        `${file}: ${n} comment lines, ${allowed[file] ?? 0} allowed`,
      );
    if (worse.length) {
      console.error(
        "New comments are not allowed. Make the code say it, or write an ADR in docs/adr.",
      );
      process.exit(1);
    }
    if (!process.env.CI && JSON.stringify(counts) !== JSON.stringify(allowed))
      writeBaseline(counts);
    console.log(
      `Comment check passed: ${Object.values(counts).reduce((a, b) => a + b, 0)} lines left.`,
    );
  },
  init() {
    writeBaseline(countLines());
  },
  list() {
    for (const { file, comments } of scan()) {
      for (const c of comments)
        console.log(`${file}:${c.line}-${c.endLine}\n${c.body}\n`);
    }
  },
  delete(...targets) {
    const wanted = new Set(
      targets.length
        ? targets
        : fs.readFileSync(0, "utf8").split(/\r?\n/).filter(Boolean),
    );
    let lines = 0;
    for (const { file, text, comments } of scan()) {
      const chosen = comments.filter((c) => wanted.delete(`${file}:${c.line}`));
      if (!chosen.length) continue;
      const next = removeComments(text, chosen);
      assertSameCode(text, next, file, chosen);
      fs.writeFileSync(file, next);
      lines += text.split("\n").length - next.split("\n").length;
    }
    for (const missing of wanted)
      console.error(`No comment starts at ${missing}`);
    console.log(`Deleted ${lines} lines.`);
    if (wanted.size) process.exit(1);
  },
};

if (process.argv[1] && path.basename(process.argv[1]) === "comments.mjs") {
  const [name = "check", ...args] = process.argv.slice(2);
  if (!commands[name]) {
    console.error(`Usage: comments.mjs ${Object.keys(commands).join("|")}`);
    process.exit(2);
  }
  commands[name](...args);
}
