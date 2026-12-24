// 오프라인 서비스 워커 원본. scripts/offline.ts 가 버전과 주소 목록 자리를 채워 out/sw.js 로 쓴다.
// 설치 때 모든 주소를 받아 두고, 하나라도 못 받으면 설치를 실패시킨다(로그인 화면이 저장되지 않게).

const VERSION = "__VERSION__";
const FILES = __FILES__;
const PREFIX = "tdc-";
const CURRENT = PREFIX + VERSION;
const BATCH = 32;
const NETWORK_ONLY = ["/api/", "/cdn-cgi/"];

function pathOf(href) {
  return new URL(href).pathname;
}

/** 다른 tdc- 캐시 이름들(현재 버전 제외). */
async function otherNames() {
  return (await caches.keys()).filter((n) => n.startsWith(PREFIX) && n !== CURRENT);
}

/** 캐시에서 경로로 찾는다(쿼리는 무시). 찾은 응답을 돌려준다. */
async function matchAny(name, paths) {
  const cache = await caches.open(name);
  for (const path of paths) {
    const hit = await cache.match(new URL(path, self.location.href).href, { ignoreSearch: true, ignoreVary: true });
    if (hit) return hit;
  }
  return undefined;
}

/** 이 버전 캐시에 없는 주소만 받는다. 이미 받은 것은 지우지 않는다(다음에 이어받기). */
async function fill() {
  const cache = await caches.open(CURRENT);
  const have = new Set((await cache.keys()).map((req) => pathOf(req.url)));
  const todo = FILES.filter((path) => !have.has(path));
  for (let i = 0; i < todo.length; i += BATCH) {
    const results = await Promise.allSettled(todo.slice(i, i + BATCH).map((path) => store(cache, path)));
    const failed = results.find((r) => r.status === "rejected");
    if (failed) throw failed.reason;
  }
}

async function store(cache, path) {
  const abs = new URL(path, self.location.href).href;
  if (path.startsWith("/_next/static/")) {
    for (const name of await otherNames()) {
      const reused = await matchAny(name, [path]);
      if (reused) {
        await cache.put(abs, reused);
        return;
      }
    }
  }
  const res = await fetch(abs, { cache: "no-store", credentials: "same-origin", redirect: "error" });
  if (!res.ok || res.type !== "basic" || res.redirected) throw new Error("받기 실패: " + path);
  await cache.put(abs, res);
}

/** 현재 캐시, 다음에 다른 tdc- 캐시 순서로 찾는다. */
async function lookup(paths) {
  for (const name of [CURRENT, ...(await otherNames())]) {
    const hit = await matchAny(name, paths);
    if (hit) return hit;
  }
  return undefined;
}

/** 브라우저가 부른 주소($ 그대로)를 저장한 표기(%24)로 맞춘다. */
function canonical(pathname) {
  try {
    return pathname.split("/").map((s) => encodeURIComponent(decodeURIComponent(s))).join("/");
  } catch {
    return pathname;
  }
}

/** 화면 주소를 찾을 후보. 화면 열기 때 끝의 / 가 빠진 주소도 본다. */
function candidates(pathname, navigate) {
  const list = [pathname];
  if (navigate && !pathname.endsWith("/") && !/\.[^/]*$/.test(pathname)) list.push(pathname + "/");
  return list;
}

async function respond(req, url) {
  const navigate = req.mode === "navigate";
  const hit = await lookup(candidates(canonical(url.pathname), navigate));
  if (hit) return hit;
  try {
    return await fetch(req);
  } catch (error) {
    if (navigate) {
      const home = await matchAny(CURRENT, ["/"]);
      if (home) return home;
    }
    throw error;
  }
}

self.addEventListener("install", (event) => {
  event.waitUntil(fill().then(() => self.skipWaiting()));
});

/** 현재 버전과 바로 이전 버전만 남긴다. 만든 순서대로 정렬된 tdc- 캐시 목록에서 고른다. */
async function cleanOld() {
  const tdc = (await caches.keys()).filter((n) => n.startsWith(PREFIX));
  const at = tdc.indexOf(CURRENT);
  const keep = new Set([CURRENT]);
  if (at > 0) keep.add(tdc[at - 1]);
  for (const name of tdc) {
    if (!keep.has(name)) await caches.delete(name);
  }
}

self.addEventListener("activate", (event) => {
  event.waitUntil(cleanOld().then(() => self.clients.claim()));
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if (url.pathname === "/sw.js" || NETWORK_ONLY.some((p) => url.pathname.startsWith(p))) return;
  event.respondWith(respond(req, url));
});

self.addEventListener("message", (event) => {
  const data = event.data;
  const port = event.ports && event.ports[0];
  if (!data || data.type !== "check" || !port) return;
  event.waitUntil(
    fill().then(
      () => port.postMessage({ ready: true }),
      () => port.postMessage({ ready: false }),
    ),
  );
});
