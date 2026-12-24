/** next build 뒤에 실행한다. out/ 의 파일 목록과 내용 해시로 out/sw.js 를 만든다. */
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";

/** 조각마다 인코딩한다. Cloudflare 는 $ 를 %24 로 바꾼 주소로 넘기므로 처음부터 그 표기를 쓴다. */
function encode(parts: string[]): string {
  return `/${parts.map(encodeURIComponent).join("/")}`;
}

/** out/ 의 파일 경로를 브라우저 주소로 바꾼다. 저장하지 않을 파일이면 null. */
export function toUrl(rel: string): string | null {
  const parts = rel.split("/");
  const base = parts[parts.length - 1];
  if (rel === "sw.js" || rel.endsWith(".map") || rel === "404.html") return null;
  if (parts[0] === "404" || parts[0] === "_not-found") return null;
  if (base === ".DS_Store") return null;
  if (rel === "index.html") return "/";
  if (base === "index.html") return encode([...parts.slice(0, -1), ""]);
  return encode(parts);
}

/** 템플릿의 __VERSION__ 과 __FILES__ 를 채운다. */
export function render(template: string, version: string, files: string[]): string {
  return template.split("__VERSION__").join(version).replace("__FILES__", () => JSON.stringify(files));
}

/** 주소와 내용으로 버전 12자리를 만든다. */
export function hashFiles(entries: { url: string; body: Buffer }[]): string {
  const hash = createHash("sha256");
  for (const e of entries) {
    hash.update(e.url);
    hash.update("\0");
    hash.update(e.body);
    hash.update("\0");
  }
  return hash.digest("hex").slice(0, 12);
}

function listFiles(dir: string, prefix = ""): string[] {
  return fs.readdirSync(dir, { withFileTypes: true }).flatMap((ent) => {
    const rel = prefix + ent.name;
    return ent.isDirectory() ? listFiles(path.join(dir, ent.name), `${rel}/`) : [rel];
  });
}

function main(): void {
  const out = path.resolve("out");
  if (!fs.existsSync(out)) throw new Error("out/ 이 없습니다. 먼저 next build 를 실행하세요.");
  const entries = listFiles(out)
    .flatMap((rel) => {
      const url = toUrl(rel);
      return url === null ? [] : [{ url, body: fs.readFileSync(path.join(out, rel)) }];
    })
    .sort((a, b) => (a.url < b.url ? -1 : a.url > b.url ? 1 : 0));
  const version = hashFiles(entries);
  const template = fs.readFileSync(path.join(__dirname, "sw.template.js"), "utf8");
  fs.writeFileSync(path.join(out, "sw.js"), render(template, version, entries.map((e) => e.url)));
  console.log(`out/sw.js 작성: 버전 ${version}, 주소 ${entries.length}개`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === __filename) main();
