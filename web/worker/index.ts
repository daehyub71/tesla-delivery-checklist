/**
 * 기록 Worker. 정적 화면(out/)과 /api/ 를 함께 낸다. 모든 요청은 먼저 누구인지 확인한다.
 */
import { identify, type Who } from "./auth";
import type { Env } from "./env";
import {
  CLEARED,
  MAX_ENTRIES,
  isEntry,
  merge,
  type Entries,
  type Entry,
} from "../src/lib/entries";

/** 본문 상한(바이트). 기록과 아침 작업 모두 이 안이어야 한다. */
const MAX_BODY_BYTES = 256 * 1024;
/** 저장되는 줄 전체의 상한. 넘게 되면 저장하지 않는다. */
const MAX_ROWS = 2000;
const MORNING_ID = 1;

const UPSERT_SQL =
  "INSERT INTO entries (key, value, at) VALUES (?, ?, ?) " +
  "ON CONFLICT(key) DO UPDATE SET value = excluded.value, at = excluded.at " +
  "WHERE excluded.at > entries.at";
/** 전부 지운 시각 이하의 다른 줄을 지운다. batch 의 마지막에 둔다. */
const CLEAR_SQL =
  "DELETE FROM entries WHERE key <> ? AND at <= (SELECT at FROM entries WHERE key = ?)";

const API_HEADERS = { "Cache-Control": "no-store", "X-Content-Type-Options": "nosniff" };
const PAGE_HEADERS = {
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "no-referrer",
  "X-Frame-Options": "DENY",
};

type Ctx = { request: Request; env: Env; url: URL; now: number };
type Handler = (ctx: Ctx) => Promise<Response>;
type Route = { method: string; path: string; roles: Who[]; run: Handler };

function isRecord(x: unknown): x is Record<string, unknown> {
  return typeof x === "object" && x !== null && !Array.isArray(x);
}

/** JSON 응답. body 가 undefined 면 본문 없이 낸다. */
function api(status: number, body?: unknown, extra: Record<string, string> = {}): Response {
  const headers = new Headers({ ...API_HEADERS, ...extra });
  if (body === undefined) return new Response(null, { status, headers });
  headers.set("Content-Type", "application/json; charset=utf-8");
  return new Response(JSON.stringify(body), { status, headers });
}

/** 글 응답(로그인 거절 · 자산 거절). */
function plain(status: number, text: string): Response {
  return new Response(text, {
    status,
    headers: { ...PAGE_HEADERS, "Content-Type": "text/plain; charset=utf-8", "Cache-Control": "private" },
  });
}

/** 자산 응답에 보안 머리글을 붙인다. 공용 캐시에 남지 않게 private 로 바꾼다. */
function assetResponse(res: Response): Response {
  const headers = new Headers(res.headers);
  for (const [name, value] of Object.entries(PAGE_HEADERS)) headers.set(name, value);
  const type = headers.get("Content-Type") ?? "";
  headers.set("Cache-Control", type.includes("text/html") ? "private, no-cache" : "private");
  return new Response(res.body, { status: res.status, statusText: res.statusText, headers });
}

function isJsonRequest(request: Request): boolean {
  const type = request.headers.get("Content-Type") ?? "";
  return type.split(";")[0].trim().toLowerCase() === "application/json";
}

/** 본문을 실제 길이로 읽는다. 상한을 넘으면 null. */
async function readBody(request: Request, limit: number): Promise<string | null> {
  if (!request.body) return "";
  const reader = request.body.getReader();
  const chunks: Uint8Array[] = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.byteLength;
    if (total > limit) {
      await reader.cancel();
      return null;
    }
    chunks.push(value);
  }
  const bytes = new Uint8Array(total);
  let offset = 0;
  for (const chunk of chunks) {
    bytes.set(chunk, offset);
    offset += chunk.byteLength;
  }
  return new TextDecoder().decode(bytes);
}

async function allRows(ctx: Ctx): Promise<Entry[]> {
  const { results } = await ctx.env.DB.prepare("SELECT key, value, at FROM entries").all<Entry>();
  return results;
}

/** 지운 시각 이후의 줄만 돌려준다(저장 상태와 같은 규칙). */
function visible(rows: Entry[]): Entry[] {
  return Object.values(merge({}, rows));
}

async function getRecords(ctx: Ctx): Promise<Response> {
  return api(200, { entries: visible(await allRows(ctx)) });
}

/**
 * 기기 시계가 빨라 서버보다 뒤인 시각을 서버 시각으로 낮춘다. 누른 순서는 1밀리초씩 벌려 지킨다.
 * 같은 시각이 되면 「전부 지우기」 바로 뒤에 누른 것까지 지워진다.
 */
function limitFuture(list: Entry[], now: number): Entry[] {
  const order = [...new Set(list.map((e) => e.at).filter((at) => at > now))].sort((a, b) => a - b);
  return list.map((e) => (e.at > now ? { ...e, at: now + order.indexOf(e.at) } : e));
}

async function postRecords(ctx: Ctx): Promise<Response> {
  const { request, env, url, now } = ctx;
  if (!isJsonRequest(request)) return api(415, { error: "type" });
  const origin = request.headers.get("Origin");
  if (!origin || origin !== url.origin) return api(403, { error: "origin" });

  const text = await readBody(request, MAX_BODY_BYTES);
  if (text === null) return api(413, { error: "size" });

  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return api(400, { error: "body" });
  }
  const list = isRecord(data) ? data.entries : undefined;
  if (!Array.isArray(list) || list.length > MAX_ENTRIES || !list.every(isEntry)) {
    return api(400, { error: "entries" });
  }
  const incoming = limitFuture(list, now);

  const current: Entries = Object.fromEntries((await allRows(ctx)).map((e) => [e.key, e]));
  if (Object.keys(merge(current, incoming)).length > MAX_ROWS) return api(409, { error: "full" });

  const statements = incoming.map((e) => env.DB.prepare(UPSERT_SQL).bind(e.key, e.value, e.at));
  statements.push(env.DB.prepare(CLEAR_SQL).bind(CLEARED, CLEARED));
  await env.DB.batch(statements);

  return api(200, { entries: visible(await allRows(ctx)), now });
}

async function getMorning(ctx: Ctx): Promise<Response> {
  const row = await ctx.env.DB.prepare("SELECT body FROM morning WHERE id = ?")
    .bind(MORNING_ID)
    .first<{ body: string }>();
  if (!row) return api(204);
  return new Response(row.body, { headers: { ...API_HEADERS, "Content-Type": "application/json; charset=utf-8" } });
}

/** 아침 작업 결과 모양을 확인하고 저장할 값을 돌려준다. */
function parseBrief(data: unknown): { ranAt: string; json: string } | null {
  if (!isRecord(data)) return null;
  const { ranAt, active, changes, prices, lastOk } = data;
  if (typeof ranAt !== "string" || Number.isNaN(Date.parse(ranAt))) return null;
  if (!Array.isArray(active) || !Array.isArray(changes)) return null;
  if (!isRecord(prices) || !isRecord(lastOk)) return null;
  return { ranAt, json: JSON.stringify(data) };
}

async function putMorning(ctx: Ctx): Promise<Response> {
  const { request, env } = ctx;
  if (!isJsonRequest(request)) return api(415, { error: "type" });
  const text = await readBody(request, MAX_BODY_BYTES);
  if (text === null) return api(413, { error: "size" });

  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch {
    return api(400, { error: "body" });
  }
  const brief = parseBrief(data);
  if (!brief) return api(400, { error: "brief" });

  const stored = await env.DB.prepare("SELECT ran_at FROM morning WHERE id = ?")
    .bind(MORNING_ID)
    .first<{ ran_at: string }>();
  if (stored && Date.parse(stored.ran_at) > Date.parse(brief.ranAt)) return api(409, { error: "stale" });

  await env.DB.prepare(
    "INSERT INTO morning (id, body, ran_at) VALUES (?, ?, ?) " +
      "ON CONFLICT(id) DO UPDATE SET body = excluded.body, ran_at = excluded.ran_at",
  )
    .bind(MORNING_ID, brief.json, brief.ranAt)
    .run();
  return api(204);
}

function login(): Promise<Response> {
  return Promise.resolve(api(302, undefined, { Location: "/" }));
}

const ROUTES: Route[] = [
  { method: "GET", path: "/api/records", roles: ["person", "mac"], run: getRecords },
  { method: "POST", path: "/api/records", roles: ["person"], run: postRecords },
  { method: "GET", path: "/api/morning", roles: ["person"], run: getMorning },
  { method: "PUT", path: "/api/morning", roles: ["mac"], run: putMorning },
  { method: "GET", path: "/api/login", roles: ["person"], run: login },
];

/** 경로 → 방법 → 역할 순서로 거른다. */
async function route(ctx: Ctx, who: Who): Promise<Response> {
  const samePath = ROUTES.filter((r) => r.path === ctx.url.pathname);
  if (samePath.length === 0) return api(404, { error: "not-found" });
  const hit = samePath.find((r) => r.method === ctx.request.method);
  if (!hit) return api(405, { error: "method" }, { Allow: samePath.map((r) => r.method).join(", ") });
  if (!hit.roles.includes(who)) return api(403, { error: "forbidden" });
  return hit.run(ctx);
}

async function handle(request: Request, env: Env, now: number): Promise<Response> {
  const url = new URL(request.url);
  const who = await identify(request, env, now);

  if (url.pathname.startsWith("/api/")) {
    if (who === null) return api(401, { error: "login" });
    return route({ request, env, url, now }, who);
  }
  if (who === null) return plain(403, "로그인이 필요합니다");
  if (who === "mac") return plain(403, "이 주소는 브라우저에서만 열 수 있습니다");
  if (request.method !== "GET" && request.method !== "HEAD") {
    return plain(405, "허용되지 않은 방법입니다");
  }
  return assetResponse(await env.ASSETS.fetch(request));
}

const worker = {
  async fetch(request: Request, env: Env): Promise<Response> {
    try {
      return await handle(request, env, Date.now());
    } catch {
      // 예외 내용과 기록 값은 로그에 남기지 않는다.
      return api(500, { error: "server" });
    }
  },
};

export default worker;
