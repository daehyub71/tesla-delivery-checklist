import { act, cleanup, renderHook } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { useOffline } from "./offline";

/** 가짜 serviceWorker. 답은 시험이 원하는 때에 보낸다. */
class FakeContainer extends EventTarget {
  controller: object | null = null;
  registered = 0;
  fail = false;
  ports: MessagePort[] = [];
  release!: () => void;
  ready = new Promise<{ active: { postMessage: (m: unknown, t: MessagePort[]) => void } }>((resolve) => {
    this.release = () => resolve({ active: { postMessage: (_m, t) => this.ports.push(t[0]) } });
  });
  register() {
    this.registered += 1;
    return this.fail ? Promise.reject(new TypeError("404")) : Promise.resolve({});
  }
}

let sw: FakeContainer;
const wait = () => act(() => new Promise<void>((r) => setTimeout(r, 20)));

/** 새 모듈로 시작한다. 등록은 모듈을 읽을 때 한 번 한다. */
async function open() {
  vi.resetModules();
  const mod = await import("./offline");
  const hook = renderHook(() => (mod.useOffline as typeof useOffline)());
  await wait();
  return hook.result;
}
async function answer(ready: boolean) {
  sw.ports.at(-1)?.postMessage({ ready });
  await wait();
}

beforeEach(() => {
  sw = new FakeContainer();
  Object.defineProperty(navigator, "serviceWorker", { value: sw, configurable: true });
});
afterEach(() => {
  cleanup();
  Reflect.deleteProperty(navigator, "serviceWorker");
});

describe("useOffline", () => {
  it("워커가 빠짐없다고 답할 때만 준비됨이다", async () => {
    const r = await open();
    expect(r.current).toBe("preparing");
    act(() => sw.release());
    await wait();
    expect(r.current).toBe("preparing");
    await answer(false);
    expect(r.current).toBe("preparing");
    window.dispatchEvent(new Event("online"));
    await wait();
    await answer(true);
    expect(r.current).toBe("ready");
  });

  it("첫 설치가 실패했으면 다시 연결될 때 다시 등록한다", async () => {
    await open();
    window.dispatchEvent(new Event("online"));
    await wait();
    expect(sw.registered).toBe(2);
  });

  it("등록이 안 되고 깔린 워커도 없으면 아무것도 보이지 않는다", async () => {
    sw.fail = true;
    expect((await open()).current).toBe("none");
  });

  it("등록이 실패해도 깔린 워커가 있으면 그 워커에게 묻는다", async () => {
    sw.fail = true;
    sw.controller = {};
    sw.release();
    const r = await open();
    await answer(true);
    expect(r.current).toBe("ready");
  });

  it("처음 깔린 것은 새 내용이 아니고 그다음 바뀐 것은 새 내용이다", async () => {
    sw.release();
    const r = await open();
    act(() => void sw.dispatchEvent(new Event("controllerchange")));
    await answer(true);
    expect(r.current).toBe("ready");
    act(() => void sw.dispatchEvent(new Event("controllerchange")));
    expect(r.current).toBe("updated");
    await answer(true);
    expect(r.current).toBe("updated");
  });
});
