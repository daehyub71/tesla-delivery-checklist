"use client";

import { useSyncExternalStore } from "react";

/** none: 서비스 워커 없음 · preparing: 받는 중 · ready: 오프라인 가능 · updated: 새 버전이 깔림 */
export type OfflineState = "none" | "preparing" | "ready" | "updated";

let state: OfflineState = "none";
let started = false;
const listeners = new Set<() => void>();

function setState(next: OfflineState): void {
  if (next === state) return;
  state = next;
  listeners.forEach((l) => l());
}

function onAnswer(ready: boolean): void {
  if (state === "updated") return;
  if (!ready) {
    setState("preparing");
    return;
  }
  setState("ready");
  // 브라우저에 저장 공간을 오래 쓰겠다고 조용히 알린다. 거절돼도 상관없다.
  Promise.resolve(navigator.storage?.persist?.()).catch(() => {});
}

/** 워커에게 빠진 것이 없는지 묻는다. 답이 늦게 와도 그때 상태를 올린다. */
async function check(): Promise<void> {
  const { active } = await navigator.serviceWorker.ready;
  if (!active) return;
  const channel = new MessageChannel();
  channel.port1.onmessage = (e: MessageEvent<{ ready?: boolean }>) => onAnswer(e.data?.ready === true);
  active.postMessage({ type: "check" }, [channel.port2]);
}

/** 등록하고 준비됐는지 본다. 앞선 설치가 실패했으면 다시 설치한다. */
async function attempt(): Promise<void> {
  const sw = navigator.serviceWorker;
  try {
    await sw.register("/sw.js", { updateViaCache: "none" });
  } catch {
    // 개발 서버처럼 워커가 없는 곳. 이미 깔린 워커가 있으면(갱신만 실패) 그 워커에게 묻는다.
    if (!sw.controller) return;
  }
  if (state === "none") setState("preparing");
  await check();
}

/** 화면에서 한 번만 시작한다. */
function start(): void {
  if (started) return;
  started = true;
  if (!navigator.serviceWorker) return;
  const sw = navigator.serviceWorker;
  let controlled = Boolean(sw.controller);
  sw.addEventListener("controllerchange", () => {
    // 처음 깔린 것은 새 내용이 아니다. 그 뒤로 바뀌면 새 배포다.
    if (controlled) setState("updated");
    controlled = true;
  });
  const retry = () => {
    if (state === "preparing" && !document.hidden) void attempt();
  };
  window.addEventListener("online", retry);
  document.addEventListener("visibilitychange", retry);
  void attempt();
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}


/** 오프라인 준비 상태를 돌려준다. 서버 그림은 none 이다. */
export function useOffline(): OfflineState {
  return useSyncExternalStore(
    subscribe,
    () => state,
    () => "none",
  );
}

if (typeof window !== "undefined") start();
