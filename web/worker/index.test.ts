// @vitest-environment node
import { readFileSync } from "node:fs";
import { DatabaseSync } from "node:sqlite";
import { fileURLToPath } from "node:url";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { D1Database, D1PreparedStatement, Env } from "./env";
import worker from "./index";
import { MAX_ENTRIES, type Entry } from "../src/lib/entries";

const ORIGIN = "http://127.0.0.1:8787";
const NOW = 1_800_000_000_000;
const SCHEMA = readFileSync(fileURLToPath(new URL("./schema.sql", import.meta.url)), "utf8");

type Param = string | number | null;

/** node:sqlite 로 D1 을 흉내 낸다. batch 는 트랜잭션으로 실행한다. */
function makeD1(): { db: D1Database; sqlite: DatabaseSync } {
  const sqlite = new DatabaseSync(":memory:");
  sqlite.exec(SCHEMA);
  const statement = (sql: string, params: Param[] = []): D1PreparedStatement =>
    ({
      bind: (...values: unknown[]) => statement(sql, values as Param[]),
      all: async () => ({ results: sqlite.prepare(sql).all(...params).map((row) => ({ ...row })) }),
      first: async () => {
        const row = sqlite.prepare(sql).get(...params);
        return row ? { ...row } : null;
      },
      run: async () => {
        sqlite.prepare(sql).run(...params);
        return { success: true };
      },
    }) as unknown as D1PreparedStatement;
  const db = {
    prepare: (sql: string) => statement(sql),
    batch: async (stmts: D1PreparedStatement[]) => {
      sqlite.exec("BEGIN");
      try {
        const out: unknown[] = [];
        for (const s of stmts) out.push(await s.run());
        sqlite.exec("COMMIT");
        return out;
      } catch (err) {
        sqlite.exec("ROLLBACK");
        throw err;
      }
    },
  } as unknown as D1Database;
  return { db, sqlite };
}

function makeEnv(overrides: Partial<Env> = {}) {
  const { db, sqlite } = makeD1();
  const assets = vi.fn(
    async () =>
      new Response("<!doctype html>", { headers: { "Content-Type": "text/html; charset=utf-8" } }),
  );
  const env: Env = { DB: db, ASSETS: { fetch: assets }, LOCAL: "1", ...overrides };
  return { env, assets, sqlite };
}

type Opts = {
  method?: string;
  role?: "mac";
  json?: unknown;
  raw?: string;
  origin?: string | null;
  type?: string | null;
};

/** 로컬 주소로 요청을 보낸다. 기본은 사람 · 올바른 Origin · JSON 형식. */
function send(env: Env, path: string, opts: Opts = {}): Promise<Response> {
  const headers = new Headers();
  if (opts.role) headers.set("x-local-role", opts.role);
  const origin = opts.origin === undefined ? ORIGIN : opts.origin;
  if (origin !== null) headers.set("Origin", origin);
  const body = opts.raw ?? (opts.json !== undefined ? JSON.stringify(opts.json) : undefined);
  const type = opts.type === undefined ? "application/json" : opts.type;
  if (body !== undefined && type !== null) headers.set("Content-Type", type);
  return worker.fetch(
    new Request(`${ORIGIN}${path}`, { method: opts.method ?? "GET", headers, body }),
    env,
  );
}

const mark = (key: string, value: string | null, at: number): Entry => ({ key, value, at });

async function postEntries(env: Env, entries: Entry[]): Promise<Response> {
  return send(env, "/api/records", { method: "POST", json: { entries } });
}

async function readRecords(env: Env): Promise<Entry[]> {
  const res = await send(env, "/api/records");
  return ((await res.json()) as { entries: Entry[] }).entries;
}

beforeEach(() => {
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(NOW);
});

afterEach(() => {
  vi.useRealTimers();
});

describe("로그인 확인", () => {
  it("test_index_anonymous_api_is_401_json", async () => {
    const { env, assets } = makeEnv({ LOCAL: undefined });
    const res = await send(env, "/api/records");
    expect(res.status).toBe(401);
    expect(await res.json()).toEqual({ error: "login" });
    expect(assets).not.toHaveBeenCalled();
  });

  it("test_index_anonymous_page_is_403_without_assets", async () => {
    const { env, assets } = makeEnv({ LOCAL: undefined });
    const res = await send(env, "/");
    expect(res.status).toBe(403);
    expect(await res.text()).toBe("로그인이 필요합니다");
    expect(assets).not.toHaveBeenCalled();
  });

  it("test_index_mac_never_gets_assets", async () => {
    const { env, assets } = makeEnv();
    const res = await send(env, "/", { role: "mac" });
    expect(res.status).toBe(403);
    expect(assets).not.toHaveBeenCalled();
  });

  it("test_index_person_asset_has_security_headers", async () => {
    const { env, assets } = makeEnv();
    const res = await send(env, "/");
    expect(res.status).toBe(200);
    expect(assets).toHaveBeenCalledTimes(1);
    expect(res.headers.get("X-Content-Type-Options")).toBe("nosniff");
    expect(res.headers.get("Referrer-Policy")).toBe("no-referrer");
    expect(res.headers.get("X-Frame-Options")).toBe("DENY");
    expect(res.headers.get("Cache-Control")).toBe("private, no-cache");
  });

  it("test_index_non_html_asset_is_private_only", async () => {
    const { env, assets } = makeEnv();
    assets.mockImplementationOnce(
      async () => new Response("body{}", { headers: { "Content-Type": "text/css" } }),
    );
    const res = await send(env, "/_next/app.css");
    expect(res.headers.get("Cache-Control")).toBe("private");
  });

  it("test_index_api_responses_are_no_store_and_nosniff", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/records");
    expect(res.headers.get("Cache-Control")).toBe("no-store");
    expect(res.headers.get("X-Content-Type-Options")).toBe("nosniff");
  });
});

describe("기록 저장 POST /api/records", () => {
  it("test_index_person_post_saves_and_returns_all", async () => {
    const { env } = makeEnv();
    const res = await postEntries(env, [mark("mark:a", "이상", NOW)]);
    expect(res.status).toBe(200);
    expect(((await res.json()) as { entries: Entry[] }).entries).toEqual([mark("mark:a", "이상", NOW)]);
  });

  it("test_index_mac_cannot_post_records", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/records", { method: "POST", role: "mac", json: { entries: [] } });
    expect(res.status).toBe(403);
  });

  it("test_index_post_non_json_is_415", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/records", { method: "POST", raw: "{}", type: "text/plain" });
    expect(res.status).toBe(415);
  });

  it("test_index_post_without_origin_is_403", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/records", { method: "POST", json: { entries: [] }, origin: null });
    expect(res.status).toBe(403);
  });

  it("test_index_post_foreign_origin_is_403", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/records", {
      method: "POST",
      json: { entries: [] },
      origin: "https://evil.example",
    });
    expect(res.status).toBe(403);
  });

  it("test_index_post_body_over_256kb_is_413", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/records", { method: "POST", raw: "x".repeat(256 * 1024 + 1) });
    expect(res.status).toBe(413);
  });

  it("test_index_post_invalid_entry_is_400", async () => {
    const { env } = makeEnv();
    const res = await postEntries(env, [mark("bad:key", "x", NOW)]);
    expect(res.status).toBe(400);
  });

  it("test_index_post_too_many_entries_is_400", async () => {
    const { env } = makeEnv();
    const entries = Array.from({ length: MAX_ENTRIES + 1 }, (_, i) => mark(`mark:n${i}`, "정상", NOW));
    const res = await postEntries(env, entries);
    expect(res.status).toBe(400);
  });

  it("test_index_post_future_at_is_lowered_to_server_time", async () => {
    const { env } = makeEnv();
    await postEntries(env, [mark("mark:a", "이상", NOW + 86_400_000)]);
    expect((await readRecords(env))[0].at).toBe(NOW);
  });

  it("test_index_post_later_wins_and_earlier_is_ignored", async () => {
    const { env } = makeEnv();
    await postEntries(env, [mark("mark:a", "이상", NOW - 100)]);
    await postEntries(env, [mark("mark:a", "정상", NOW - 200)]);
    expect((await readRecords(env))[0].value).toBe("이상");
    await postEntries(env, [mark("mark:a", "정상", NOW - 50)]);
    expect((await readRecords(env))[0].value).toBe("정상");
  });

  it("test_index_old_records_do_not_return_after_cleared", async () => {
    const { env } = makeEnv();
    await postEntries(env, [
      mark("bought:a", "가게", NOW - 2000),
      mark("mark:b", "정상", NOW - 1000),
    ]);
    await postEntries(env, [mark("cleared", "1", NOW - 500)]);
    expect((await readRecords(env)).map((e) => e.key)).toEqual(["cleared"]);

    await postEntries(env, [mark("bought:c", "가게", NOW - 600)]);
    expect((await readRecords(env)).map((e) => e.key)).toEqual(["cleared"]);

    await postEntries(env, [mark("bought:d", "가게", NOW - 100)]);
    expect((await readRecords(env)).map((e) => e.key).sort()).toEqual(["bought:d", "cleared"]);
  });

  it("test_index_total_over_2000_rows_is_409_and_nothing_saved", async () => {
    const { env, sqlite } = makeEnv();
    const insert = sqlite.prepare("INSERT INTO entries (key, value, at) VALUES (?, ?, ?)");
    for (let i = 0; i < 2000; i++) insert.run(`old:${i}`, "x", 1);
    const res = await postEntries(env, [mark("mark:new", "정상", NOW)]);
    expect(res.status).toBe(409);
    const count = sqlite.prepare("SELECT COUNT(*) AS n FROM entries").get() as { n: number };
    expect(count.n).toBe(2000);
  });

  it("test_index_db_failure_is_500_without_details", async () => {
    const env = makeEnv().env;
    env.DB = {
      prepare: () => {
        throw new Error("secret-boom");
      },
      batch: async () => [],
    } as unknown as D1Database;
    const res = await send(env, "/api/records");
    expect(res.status).toBe(500);
    const text = await res.text();
    expect(JSON.parse(text)).toEqual({ error: "server" });
    expect(text).not.toContain("secret-boom");
  });
});

describe("기록 읽기 GET /api/records", () => {
  it("test_index_mac_can_read_records", async () => {
    const { env } = makeEnv();
    await postEntries(env, [mark("mark:a", "정상", NOW)]);
    const res = await send(env, "/api/records", { role: "mac" });
    expect(res.status).toBe(200);
  });
});

describe("아침 작업", () => {
  const brief = (ranAt: string) => ({ ranAt, active: [], changes: [], prices: {}, lastOk: {} });

  it("test_index_person_cannot_put_morning", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/morning", { method: "PUT", json: brief("2027-01-01T07:00:00+09:00") });
    expect(res.status).toBe(403);
  });

  it("test_index_mac_puts_and_person_reads_morning", async () => {
    const { env } = makeEnv();
    expect((await send(env, "/api/morning")).status).toBe(204);

    const put = await send(env, "/api/morning", {
      method: "PUT",
      role: "mac",
      json: brief("2027-01-01T07:00:00+09:00"),
    });
    expect(put.status).toBe(204);

    const get = await send(env, "/api/morning");
    expect(get.status).toBe(200);
    expect(await get.json()).toEqual(brief("2027-01-01T07:00:00+09:00"));
  });

  it("test_index_mac_cannot_read_morning", async () => {
    const { env } = makeEnv();
    expect((await send(env, "/api/morning", { role: "mac" })).status).toBe(403);
  });

  it("test_index_put_morning_bad_shape_is_400", async () => {
    const { env } = makeEnv();
    const put = (json: unknown) => send(env, "/api/morning", { method: "PUT", role: "mac", json });
    expect((await put({ ranAt: "2027-01-01T07:00:00+09:00", changes: [], prices: {}, lastOk: {} })).status).toBe(400);
    expect((await put({ ...brief("not a date") })).status).toBe(400);
    expect((await put({ ...brief("2027-01-01T07:00:00+09:00"), prices: [] })).status).toBe(400);
  });

  it("test_index_put_morning_older_than_stored_is_409", async () => {
    const { env } = makeEnv();
    const put = (ranAt: string) => send(env, "/api/morning", { method: "PUT", role: "mac", json: brief(ranAt) });
    expect((await put("2027-01-02T07:00:00+09:00")).status).toBe(204);
    expect((await put("2027-01-01T07:00:00+09:00")).status).toBe(409);
  });

  it("test_index_put_morning_non_json_is_415", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/morning", { method: "PUT", role: "mac", raw: "{}", type: "text/plain" });
    expect(res.status).toBe(415);
  });

  it("test_index_put_morning_over_256kb_is_413", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/morning", {
      method: "PUT",
      role: "mac",
      raw: "x".repeat(256 * 1024 + 1),
    });
    expect(res.status).toBe(413);
  });
});

describe("로그인 경로와 방법", () => {
  it("test_index_login_redirects_person_to_root", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/login");
    expect(res.status).toBe(302);
    expect(res.headers.get("Location")).toBe("/");
  });

  it("test_index_login_forbidden_for_mac", async () => {
    const { env } = makeEnv();
    expect((await send(env, "/api/login", { role: "mac" })).status).toBe(403);
  });

  it("test_index_unknown_api_path_is_404", async () => {
    const { env } = makeEnv();
    expect((await send(env, "/api/nope")).status).toBe(404);
  });

  it("test_index_wrong_method_is_405_with_allow", async () => {
    const { env } = makeEnv();
    const res = await send(env, "/api/records", { method: "DELETE" });
    expect(res.status).toBe(405);
    expect(res.headers.get("Allow")).toBe("GET, POST");
    expect((await send(env, "/api/morning", { method: "POST", json: {} })).status).toBe(405);
  });
});

describe("시계가 빠른 기기", () => {
  it("test_index_press_right_after_clear_survives_clamping", async () => {
    const { env } = makeEnv();
    const ahead = NOW + 3_600_000;
    await postEntries(env, [
      mark("mark:new", "정상", ahead + 500),
      mark("mark:old", "이상", ahead - 500),
      mark("cleared", "1", ahead),
    ]);
    expect((await readRecords(env)).map((e) => e.key).sort()).toEqual(["cleared", "mark:new"]);
  });

  it("test_index_post_returns_server_time", async () => {
    const { env } = makeEnv();
    expect(await (await postEntries(env, [])).json()).toEqual({ entries: [], now: NOW });
  });
});
