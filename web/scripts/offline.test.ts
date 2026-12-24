import { readFileSync } from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { describe, expect, it } from "vitest";
import { hashFiles, render, toUrl } from "./offline";

const TEMPLATE = readFileSync(path.join(__dirname, "sw.template.js"), "utf8");
const ORIGIN = "https://app.test";

type Res = { ok: boolean; status: number; type: string; redirected: boolean; body: string };
type Req = { url: string; method?: string; mode?: string };

const good = (body: string): Res => ({ ok: true, status: 200, type: "basic", redirected: false, body });

/** 가짜 Cache. 키는 절대 주소 문자열이다. */
class FakeCache {
  entries = new Map<string, Res>();
  async keys() {
    return [...this.entries.keys()].map((url) => ({ url }));
  }
  async match(req: Req | string) {
    return this.entries.get(typeof req === "string" ? req : req.url);
  }
  async put(req: Req | string, res: Res) {
    this.entries.set(typeof req === "string" ? req : req.url, res);
  }
}

/** 가짜 브라우저 환경. 여러 번 설치해도 캐시와 네트워크 상태는 이어진다. */
function makeWorld() {
  const maps = new Map<string, FakeCache>();
  const world = {
    maps,
    calls: [] as { url: string; init?: unknown }[],
    skipped: 0,
    net: (url: string): Promise<Res> => Promise.resolve(good(new URL(url).pathname)),
    caches: {
      async open(name: string) {
        if (!maps.has(name)) maps.set(name, new FakeCache());
        return maps.get(name)!;
      },
      async keys() {
        return [...maps.keys()];
      },
      async delete(name: string) {
        return maps.delete(name);
      },
    },
    fetch: async (input: string | Req, init?: unknown) => {
      const url = typeof input === "string" ? input : input.url;
      world.calls.push({ url, init });
      return world.net(url);
    },
  };
  return world;
}
type World = ReturnType<typeof makeWorld>;

/** 템플릿을 render 해 vm 에서 돌리고, 등록된 이벤트 처리기를 돌려준다. */
function boot(world: World, files: string[], version: string) {
  const listeners: Record<string, (event: Record<string, unknown>) => void> = {};
  const self = {
    location: { href: `${ORIGIN}/`, origin: ORIGIN },
    addEventListener: (type: string, fn: (event: Record<string, unknown>) => void) => {
      listeners[type] = fn;
    },
    skipWaiting: () => {
      world.skipped += 1;
      return Promise.resolve();
    },
    clients: { claim: () => Promise.resolve() },
  };
  const ctx = vm.createContext({ self, caches: world.caches, fetch: world.fetch, URL });
  vm.runInContext(render(TEMPLATE, version, files), ctx);
  return listeners;
}

/** 이벤트를 보낸다. waitUntil 로 넘긴 약속과 respondWith 로 넘긴 응답을 돌려준다. */
function fire(listeners: Record<string, (e: Record<string, unknown>) => void>, type: string, extra: Record<string, unknown> = {}) {
  const pending: Promise<unknown>[] = [];
  let responded: Promise<unknown> | undefined;
  listeners[type]({
    ...extra,
    waitUntil: (p: Promise<unknown>) => pending.push(p),
    respondWith: (p: Promise<unknown>) => {
      responded = p;
    },
  });
  return { done: Promise.allSettled(pending), response: responded };
}

function get(url: string, mode = "cors") {
  return { url: `${ORIGIN}${url}`, method: "GET", mode };
}

async function install(world: World, files: string[], version = "v1") {
  const [result] = await fire(boot(world, files, version), "install").done;
  return result.status;
}

const FILES = ["/", "/day/", "/day/index.txt", "/_next/static/a.js"];

describe("toUrl", () => {
  it.each([
    ["index.html", "/"],
    ["day/index.html", "/day/"],
    ["day/index.txt", "/day/index.txt"],
    ["_next/static/chunks/a.js", "/_next/static/chunks/a.js"],
    ["item/a b.webp", "/item/a%20b.webp"],
    ["가/index.html", "/%EA%B0%80/"],
    ["todo/a/__next.todo.$d$id.txt", "/todo/a/__next.todo.%24d%24id.txt"],
  ])("%s 는 %s 가 된다", (rel, url) => {
    expect(toUrl(rel)).toBe(url);
  });

  it.each(["sw.js", "_next/x.js.map", "404.html", "404/index.html", "_not-found/index.html", ".DS_Store", "day/.DS_Store"])(
    "%s 는 저장하지 않는다",
    (rel) => {
      expect(toUrl(rel)).toBeNull();
    },
  );
});

describe("render", () => {
  it("버전과 주소 목록을 넣는다", () => {
    const out = render('const V="__VERSION__"; const F=__FILES__; const W="__VERSION__";', "abc", ["/", "/x y/"]);
    expect(out).toBe('const V="abc"; const F=["/","/x y/"]; const W="abc";');
  });

  it("$ 글자가 있어도 그대로 넣는다", () => {
    expect(render("const F=__FILES__;", "v", ["/$&/"])).toBe('const F=["/$&/"];');
  });
});

describe("hashFiles", () => {
  it("12자리 16진수이고 내용에 따라 달라진다", () => {
    const a = hashFiles([{ url: "/", body: Buffer.from("a") }]);
    const b = hashFiles([{ url: "/", body: Buffer.from("b") }]);
    expect(a).toMatch(/^[0-9a-f]{12}$/);
    expect(a).not.toBe(b);
  });
});

describe("sw.js 설치", () => {
  it("전부 받으면 설치가 끝나고 모든 주소가 저장된다", async () => {
    const world = makeWorld();
    expect(await install(world, FILES)).toBe("fulfilled");
    expect([...world.maps.get("tdc-v1")!.entries.keys()].map((u) => new URL(u).pathname).sort()).toEqual([...FILES].sort());
    expect(world.skipped).toBe(1);
  });

  it.each([
    ["리다이렉트", { ...good("login"), redirected: true }],
    ["401", { ...good("login"), ok: false, status: 401 }],
  ])("%s 응답이 하나라도 있으면 설치가 실패하고 그 주소는 저장되지 않는다", async (_, bad) => {
    const world = makeWorld();
    world.net = (url) => Promise.resolve(new URL(url).pathname === "/day/" ? bad : good("ok"));
    expect(await install(world, FILES)).toBe("rejected");
    expect(world.maps.get("tdc-v1")!.entries.has(`${ORIGIN}/day/`)).toBe(false);
    expect(world.skipped).toBe(0);
  });

  it("다시 시도하면 빠진 것만 받는다", async () => {
    const world = makeWorld();
    world.net = (url) => (new URL(url).pathname === "/day/" ? Promise.reject(new TypeError("net")) : Promise.resolve(good("ok")));
    expect(await install(world, FILES)).toBe("rejected");

    world.net = (url) => Promise.resolve(good(new URL(url).pathname));
    world.calls = [];
    expect(await install(world, FILES)).toBe("fulfilled");
    expect(world.calls.map((c) => c.url)).toEqual([`${ORIGIN}/day/`]);
  });

  it("받을 때는 캐시 없이, 같은 출처 쿠키만, 리다이렉트 금지로 요청한다", async () => {
    const world = makeWorld();
    await install(world, ["/"]);
    expect(world.calls[0].init).toEqual({ cache: "no-store", credentials: "same-origin", redirect: "error" });
  });

  it("/_next/static/ 은 다른 버전 캐시에 있으면 받지 않고 재사용한다", async () => {
    const world = makeWorld();
    const old = await world.caches.open("tdc-v0");
    await old.put(`${ORIGIN}/_next/static/a.js`, good("old-a"));
    expect(await install(world, FILES, "v1")).toBe("fulfilled");
    expect(world.calls.map((c) => c.url)).not.toContain(`${ORIGIN}/_next/static/a.js`);
    expect(world.maps.get("tdc-v1")!.entries.get(`${ORIGIN}/_next/static/a.js`)?.body).toBe("old-a");
  });
});

describe("sw.js 요청 처리", () => {
  it("API·로그인·Cloudflare·sw.js 요청은 가로채지 않는다", async () => {
    const world = makeWorld();
    await install(world, FILES);
    const l = boot(world, FILES, "v1");
    for (const url of ["/api/records", "/api/login", "/cdn-cgi/x", "/sw.js"]) {
      expect(fire(l, "fetch", { request: get(url) }).response).toBeUndefined();
    }
  });

  it("오프라인이면 저장본으로 연다", async () => {
    const world = makeWorld();
    await install(world, FILES);
    world.net = () => Promise.reject(new TypeError("offline"));
    const l = boot(world, FILES, "v1");

    const day = await fire(l, "fetch", { request: get("/day", "navigate") }).response;
    expect((day as Res).body).toBe("/day/");

    const rsc = await fire(l, "fetch", { request: get("/day/index.txt?_rsc=1") }).response;
    expect((rsc as Res).body).toBe("/day/index.txt");

    const lost = await fire(l, "fetch", { request: get("/nope/", "navigate") }).response;
    expect((lost as Res).body).toBe("/");
  });

  it("$ 가 든 주소는 인코딩한 표기로 저장한 것을 찾는다", async () => {
    const world = makeWorld();
    const l = boot(world, ["/", "/a/x.%24d%24id.txt"], "v1");
    await fire(l, "install").done;
    world.net = () => Promise.reject(new TypeError("offline"));
    const res = await fire(l, "fetch", { request: get("/a/x.$d$id.txt?_rsc=1") }).response;
    expect((res as Res).body).toBe("/a/x.%24d%24id.txt");
  });

  it("POST 는 건드리지 않는다", async () => {
    const world = makeWorld();
    await install(world, FILES);
    const l = boot(world, FILES, "v1");
    expect(fire(l, "fetch", { request: { ...get("/day/"), method: "POST" } }).response).toBeUndefined();
  });

  it("check 메시지에 준비 여부를 답한다", async () => {
    const world = makeWorld();
    await install(world, FILES);
    const port = { messages: [] as unknown[], postMessage(m: unknown) { this.messages.push(m); } };
    fire(boot(world, FILES, "v1"), "message", { data: { type: "check" }, ports: [port] });
    await new Promise((r) => setTimeout(r, 0));
    expect(port.messages).toEqual([{ ready: true }]);

    world.net = () => Promise.reject(new TypeError("offline"));
    const port2 = { messages: [] as unknown[], postMessage(m: unknown) { this.messages.push(m); } };
    const { done } = fire(boot(world, [...FILES, "/new/"], "v2"), "message", { data: { type: "check" }, ports: [port2] });
    await done;
    expect(port2.messages).toEqual([{ ready: false }]);
  });
});

describe("sw.js 정리", () => {
  it("현재와 바로 이전 tdc- 캐시만 남기고 다른 이름 캐시는 건드리지 않는다", async () => {
    const world = makeWorld();
    await world.caches.open("tdc-v0");
    await world.caches.open("other-app");
    await world.caches.open("tdc-v1");
    await install(world, FILES, "v2");
    await fire(boot(world, FILES, "v2"), "activate").done;
    expect(await world.caches.keys()).toEqual(["other-app", "tdc-v1", "tdc-v2"]);
  });
});
