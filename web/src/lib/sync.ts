"use client";

import { useEffect, useState, useSyncExternalStore } from "react";
import { MAX_ENTRIES, type Entry } from "./entries";
import { applyServer, onChange, onLocalChange, setServerTime, unsentEntries } from "./records";
import type { Morning } from "./types";

/** local: 기록 서버가 없는 화면. login: 로그인이 풀림. offline: 네트워크 없음. error: 그 밖의 실패. */
export type SyncState = "local" | "synced" | "waiting" | "offline" | "login" | "error";
export type SyncView = { state: SyncState; unsent: number };

const TIMEOUT_MS = 10_000;
/** 누른 뒤 이만큼 기다렸다가 보낸다(여러 번 누르면 한 번에). */
const SAVE_DELAY_MS = 800;
/** offline·error 일 때 다시 시도하는 간격(화면이 보일 때만). */
const RETRY_MS = 60_000;
const MORNING_KEY = "tdc-morning-v1";
const MORNING_KINDS: readonly unknown[] = ["가격", "최저가", "추천 바꾸기", "새 후보", "새 업체", "제도"];
const SERVER_VIEW: SyncView = { state: "local", unsent: 0 };

let state: SyncState = "local";
let view: SyncView = SERVER_VIEW;
/** 404·405·501: 기록 서버가 없다. 이후 자동 재시도 안 함. */
let serverMissing = false;
let running = false;
let again = false;
let started = false;
let saveTimer: ReturnType<typeof setTimeout> | undefined;
const listeners = new Set<() => void>();

function notify(): void {
  for (const l of listeners) l();
}

function setState(next: SyncState): void {
  state = next;
  notify();
}

/** 상태와 아직 안 보낸 수가 같으면 같은 참조를 준다. */
function snapshot(): SyncView {
  const unsent = unsentEntries().length;
  if (view.state !== state || view.unsent !== unsent) view = { state, unsent };
  return view;
}

function serverSnapshot(): SyncView {
  return SERVER_VIEW;
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

function isObject(x: unknown): x is Record<string, unknown> {
  return typeof x === "object" && x !== null && !Array.isArray(x);
}

/** 기록 줄의 모양만 본다. 이름과 값의 규칙은 applyServer 가 본다. */
function isRow(x: unknown): x is Entry {
  return (
    isObject(x) &&
    typeof x.key === "string" &&
    (x.value === null || typeof x.value === "string") &&
    Number.isSafeInteger(x.at)
  );
}

/** 서버 응답 한 번을 보낸다. 결과 상태를 돌려주고, 맞으면 기록을 합친다. */
async function sendChunk(chunk: Entry[]): Promise<SyncState | "synced"> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), TIMEOUT_MS);
  try {
    let res: Response;
    try {
      res = await fetch("/api/records", {
        method: "POST",
        credentials: "same-origin",
        redirect: "manual",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ entries: chunk }),
        signal: controller.signal,
      });
    } catch {
      return "offline";
    }
    if (res.type === "opaqueredirect" || res.redirected) return "login";
    if (res.status === 404 || res.status === 405 || res.status === 501) {
      serverMissing = true;
      return "local";
    }
    if (res.status === 401 || res.status === 403) return "login";
    if (res.status !== 200) return "error";
    const body: unknown = await res.json();
    const entries = isObject(body) && Array.isArray(body.entries) ? body.entries : null;
    if (!entries || !entries.every(isRow)) return "error";
    if (isObject(body) && Number.isSafeInteger(body.now)) setServerTime(body.now as number);
    // 저장해 둔 옛 화면은 새로 생긴 이름을 모를 수 있다. 모르는 줄은 건너뛴다(applyServer 가 거른다)
    applyServer(entries, chunk);
    return "synced";
  } catch {
    return controller.signal.aborted ? "offline" : "error";
  } finally {
    clearTimeout(timer);
  }
}

/** 안 보낸 줄을 MAX_ENTRIES 씩 나눠 보낸다. 안 보낼 것이 없어도 한 번 불러 서버 기록을 받는다. */
async function runOnce(): Promise<void> {
  const all = unsentEntries();
  const chunks: Entry[][] = [];
  for (let i = 0; i < all.length; i += MAX_ENTRIES) chunks.push(all.slice(i, i + MAX_ENTRIES));
  if (chunks.length === 0) chunks.push([]);
  for (const chunk of chunks) {
    const result = await sendChunk(chunk);
    if (result !== "synced") {
      setState(result);
      return;
    }
  }
  setState("synced");
}

/** 기록을 서버와 맞춘다. 한 번에 하나만 돌고, 도는 동안 또 부르면 끝난 뒤 한 번 더 돈다. */
export async function syncNow(): Promise<SyncState> {
  if (serverMissing) return state;
  if (running) {
    again = true;
    return state;
  }
  running = true;
  // 다시 시도하는 동안 알림 띠가 깜빡이지 않게 실패 상태는 결과가 나올 때까지 둔다
  if (state === "local" || state === "synced") setState("waiting");
  try {
    do {
      again = false;
      await runOnce();
    } while (again && !serverMissing);
  } finally {
    running = false;
  }
  return state;
}

/** 동기화 예약을 건다. 화면을 열면 한 번 맞추고, 누르면 0.8초 뒤, 연결·화면 복귀·실패 뒤 주기적으로. 한 번만 건다. */
export function startSync(): void {
  if (started || typeof window === "undefined") return;
  started = true;
  onLocalChange(() => {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => {
      void syncNow();
    }, SAVE_DELAY_MS);
  });
  onChange(notify);
  window.addEventListener("online", () => {
    void syncNow();
  });
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) void syncNow();
  });
  window.setInterval(() => {
    if (!document.hidden && (state === "offline" || state === "error")) void syncNow();
  }, RETRY_MS);
  void syncNow();
}

/** 동기화 상태와 아직 안 보낸 기록 수. */
export function useSync(): SyncView {
  useEffect(() => {
    startSync();
  }, []);
  return useSyncExternalStore(subscribe, snapshot, serverSnapshot);
}

/** 아침 작업 결과인지 모양을 검사한다. */
export function isMorning(x: unknown): x is Morning {
  if (!isObject(x)) return false;
  const { ranAt, active, lastOk, prices, changes } = x;
  if (typeof ranAt !== "string" || Number.isNaN(Date.parse(ranAt))) return false;
  if (!Array.isArray(active) || !active.every((a) => a === "후기" || a === "가격" || a === "제도")) return false;
  if (!isObject(lastOk) || !Object.values(lastOk).every((v) => v === undefined || typeof v === "string")) return false;
  if (
    !isObject(prices) ||
    !Object.values(prices).every((row) => isObject(row) && Object.values(row).every((n) => typeof n === "number"))
  ) {
    return false;
  }
  return (
    Array.isArray(changes) &&
    changes.every(
      (c) =>
        isObject(c) &&
        typeof c.id === "string" &&
        MORNING_KINDS.includes(c.kind) &&
        typeof c.text === "string" &&
        typeof c.url === "string" &&
        typeof c.day === "string",
    )
  );
}

function savedMorning(): Morning | null {
  try {
    const raw = window.localStorage.getItem(MORNING_KEY);
    if (raw === null) return null;
    const v: unknown = JSON.parse(raw);
    return isMorning(v) ? v : null;
  } catch {
    return null;
  }
}

function saveMorning(m: Morning): void {
  try {
    window.localStorage.setItem(MORNING_KEY, JSON.stringify(m));
  } catch {
    // 저장이 막혀도 화면은 받은 것을 쓴다.
  }
}

async function fetchMorning(): Promise<Morning | null> {
  try {
    const res = await fetch("/api/morning", { credentials: "same-origin", cache: "no-store" });
    if (res.status !== 200) return null;
    const body: unknown = await res.json();
    return isMorning(body) ? body : null;
  } catch {
    return null;
  }
}

/** ranAt 이 가장 새것. 같으면 앞에 있는 것. */
function newest(list: (Morning | null)[]): Morning | null {
  let best: Morning | null = null;
  for (const m of list) {
    if (m && (best === null || Date.parse(m.ranAt) > Date.parse(best.ranAt))) best = m;
  }
  return best;
}

/** 화면을 열 때와 다시 보일 때 아침 결과를 읽는다. 서버 그림과 실패 때는 built 를 쓴다. */
export function useMorning(built: Morning): Morning {
  const [shown, setShown] = useState<Morning>(built);
  useEffect(() => {
    let alive = true;
    const load = async (): Promise<void> => {
      const fetched = await fetchMorning();
      if (fetched) saveMorning(fetched);
      const best = newest([built, savedMorning(), fetched]) ?? built;
      if (alive) setShown(best);
    };
    const onVisible = (): void => {
      if (!document.hidden) void load();
    };
    void load();
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      alive = false;
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [built]);
  return shown;
}
