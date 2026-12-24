import { renderHook, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import morningJson from "../../../data/sample/morning.json";
import type { Morning } from "./types";

type Records = typeof import("./records");
type Sync = typeof import("./sync");

const KEY = "tdc-entries-v2";
const MORNING_KEY = "tdc-morning-v1";
const SAMPLE = morningJson as unknown as Morning;
const DAY = "2026-01-05T00:00:00.000Z";

/** 모듈 상태를 시험마다 새로 만든다. */
async function load(): Promise<{ rec: Records; sy: Sync }> {
  vi.resetModules();
  const rec = await import("./records");
  const sy = await import("./sync");
  return { rec, sy };
}

/** 파일 한 장: 줄 두 개. */
function file(rows: { key: string; value: string | null; at?: number }[]): string {
  return JSON.stringify({
    app: "tesla-delivery-checklist",
    version: 1,
    entries: rows.map((r) => ({ key: r.key, value: r.value, at: r.at ?? 1 })),
  });
}

const SAMPLE_FILE = file([
  { key: "check:a", value: DAY },
  { key: "date:contract", value: "2026-01-05" },
]);

/** 응답 흉내. */
function reply(status: number, body?: unknown, extra: Record<string, unknown> = {}): Response {
  return { status, type: "basic", redirected: false, json: async () => body, ...extra } as unknown as Response;
}

/** 받은 줄을 그대로 돌려주는 서버 흉내. */
function echo(_url: unknown, init?: RequestInit): Response {
  const body = JSON.parse(String(init?.body ?? "{}")) as { entries: unknown[] };
  return reply(200, { entries: body.entries });
}

const fetchMock = vi.fn();

beforeEach(() => {
  window.localStorage.clear();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

describe("syncNow 보내기와 상태", () => {
  it("연결이 끊겼을 때 누른 것은 저장되고, 연결되면 올라가며 안 보낸 것이 0이 된다", async () => {
    const { rec, sy } = await load();
    rec.importRecords(SAMPLE_FILE);
    fetchMock.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    expect(await sy.syncNow()).toBe("offline");
    expect(rec.unsentEntries()).toHaveLength(2);

    fetchMock.mockImplementation(echo);
    expect(await sy.syncNow()).toBe("synced");
    expect(rec.unsentEntries()).toHaveLength(0);
    const body = JSON.parse(String(fetchMock.mock.calls.at(-1)?.[1]?.body));
    expect(body.entries.map((e: { key: string }) => e.key).sort()).toEqual(["check:a", "date:contract"]);
    const [url, init] = fetchMock.mock.calls.at(-1) ?? [];
    expect(url).toBe("/api/records");
    expect(init).toMatchObject({ method: "POST", credentials: "same-origin", redirect: "manual" });
  });

  it("404 이면 local 이고 그 뒤로 다시 부르지 않는다", async () => {
    const { rec, sy } = await load();
    rec.importRecords(SAMPLE_FILE);
    fetchMock.mockResolvedValue(reply(404));
    expect(await sy.syncNow()).toBe("local");
    expect(await sy.syncNow()).toBe("local");
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(rec.unsentEntries()).toHaveLength(2);
  });

  it("로그인이 풀리면(리다이렉트·401) login 이고 기록은 그대로", async () => {
    const { rec, sy } = await load();
    rec.importRecords(SAMPLE_FILE);
    fetchMock.mockResolvedValueOnce(reply(0, undefined, { type: "opaqueredirect" }));
    expect(await sy.syncNow()).toBe("login");
    fetchMock.mockResolvedValueOnce(reply(401));
    expect(await sy.syncNow()).toBe("login");
    expect(rec.unsentEntries()).toHaveLength(2);
  });

  it("그 밖의 실패(500, 모양이 다른 응답)는 error 이고 기록을 지우지 않는다", async () => {
    const { rec, sy } = await load();
    rec.importRecords(SAMPLE_FILE);
    fetchMock.mockResolvedValueOnce(reply(500));
    expect(await sy.syncNow()).toBe("error");
    fetchMock.mockResolvedValueOnce(reply(200, { entries: [{ key: "bad" }] }));
    expect(await sy.syncNow()).toBe("error");
    expect(rec.unsentEntries()).toHaveLength(2);
  });

  it("옛 화면이 모르는 이름의 줄을 받아도 나머지는 반영한다", async () => {
    const { rec, sy } = await load();
    const at = Date.now();
    const rows = [{ key: "later:x", value: "1", at }, { key: "tint", value: "1", at }];
    fetchMock.mockResolvedValueOnce(reply(200, { entries: rows }));
    expect(await sy.syncNow()).toBe("synced");
    expect(rec.exportRecords()).toContain('"tint"');
    expect(rec.exportRecords()).not.toContain("later:x");
  });

  it("500 줄을 넘으면 나눠서 두 번 보낸다", async () => {
    const { rec, sy } = await load();
    const rows = Array.from({ length: 501 }, (_, i) => ({ key: `check:c${i}`, value: DAY }));
    rec.importRecords(file(rows));
    fetchMock.mockImplementation(echo);
    expect(await sy.syncNow()).toBe("synced");
    expect(fetchMock).toHaveBeenCalledTimes(2);
    const sizes = fetchMock.mock.calls.map((c) => JSON.parse(String(c[1].body)).entries.length);
    expect(sizes).toEqual([500, 1]);
  });

  it("서버가 시각을 낮춰 돌려줘도 서버 것을 따른다", async () => {
    const { rec, sy } = await load();
    rec.importRecords(file([{ key: "date:contract", value: "2026-01-05" }]));
    fetchMock.mockResolvedValueOnce(reply(200, { entries: [{ key: "date:contract", value: "2026-02-02", at: 1 }] }));
    await sy.syncNow();
    const saved = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
    expect(saved.entries["date:contract"].value).toBe("2026-02-02");
  });

  it("시계가 느린 기기도 서버 시각에 맞춰 찍는다", async () => {
    const { rec, sy } = await load();
    const ahead = Date.now() + 600_000;
    fetchMock.mockResolvedValue(reply(200, { entries: [], now: ahead }));
    await sy.syncNow();
    rec.importRecords(file([{ key: "date:contract", value: "2026-01-05" }]));
    expect(rec.unsentEntries()[0].at).toBeGreaterThanOrEqual(ahead);
  });

  it("보내는 사이 새로 누른 줄은 지키고 아직 안 보낸 것으로 남긴다", async () => {
    const { rec, sy } = await load();
    rec.importRecords(file([{ key: "check:a", value: DAY }]));
    fetchMock.mockImplementationOnce(async (url: unknown, init?: RequestInit) => {
      rec.importRecords(file([{ key: "check:a", value: "2026-01-09T00:00:00.000Z" }]));
      return echo(url, init);
    });
    await sy.syncNow();
    const saved = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
    expect(saved.entries["check:a"].value).toBe("2026-01-09T00:00:00.000Z");
    expect(saved.unsent).toEqual(["check:a"]);
  });

  it("다른 기기에서 전부 지웠으면 올렸던 줄도 사라진다", async () => {
    const { rec, sy } = await load();
    rec.importRecords(SAMPLE_FILE);
    fetchMock.mockImplementation(echo);
    await sy.syncNow();
    fetchMock.mockResolvedValueOnce(reply(200, { entries: [] }));
    await sy.syncNow();
    const saved = JSON.parse(window.localStorage.getItem(KEY) ?? "{}");
    expect(saved.entries).toEqual({});
  });

  it("누른 뒤 0.8초 뒤에 한 번 보내고, 그 사이 여러 번 눌러도 묶인다", async () => {
    vi.useFakeTimers();
    const { rec, sy } = await load();
    fetchMock.mockImplementation(echo);
    sy.startSync();
    await vi.advanceTimersByTimeAsync(10);
    fetchMock.mockClear();

    rec.importRecords(SAMPLE_FILE);
    await vi.advanceTimersByTimeAsync(400);
    rec.importRecords(SAMPLE_FILE);
    await vi.advanceTimersByTimeAsync(799);
    expect(fetchMock).not.toHaveBeenCalled();
    await vi.advanceTimersByTimeAsync(1);
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe("useMorning 아침 결과", () => {
  it("새 아침 결과를 받아 보여 주고 저장해 둔다", async () => {
    const { sy } = await load();
    const newer = { ...SAMPLE, ranAt: "2026-01-06T07:00:00+09:00" };
    fetchMock.mockResolvedValue(reply(200, newer));
    const built = { ...SAMPLE, ranAt: "2026-01-05T07:00:00+09:00" };
    const { result } = renderHook(() => sy.useMorning(built));
    await waitFor(() => expect(result.current.ranAt).toBe(newer.ranAt));
    expect(JSON.parse(window.localStorage.getItem(MORNING_KEY) ?? "{}").ranAt).toBe(newer.ranAt);
  });

  it("연결이 없으면 저장된 더 새 결과를 쓰고, 204 면 built 를 쓴다", async () => {
    const { sy } = await load();
    const saved = { ...SAMPLE, ranAt: "2026-01-06T07:00:00+09:00" };
    window.localStorage.setItem(MORNING_KEY, JSON.stringify(saved));
    fetchMock.mockRejectedValue(new TypeError("offline"));
    const built = { ...SAMPLE, ranAt: "2026-01-05T07:00:00+09:00" };
    const { result } = renderHook(() => sy.useMorning(built));
    await waitFor(() => expect(result.current.ranAt).toBe(saved.ranAt));

    window.localStorage.clear();
    fetchMock.mockResolvedValue(reply(204));
    const second = renderHook(() => sy.useMorning(built));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    expect(second.result.current).toBe(built);
  });

  it("모양이 다른 아침 결과는 받지 않는다", async () => {
    const { sy } = await load();
    expect(sy.isMorning(SAMPLE)).toBe(true);
    expect(sy.isMorning({ ...SAMPLE, active: ["없음"] })).toBe(false);
    expect(sy.isMorning({ ...SAMPLE, active: ["제도"], lastOk: { 제도: "2026-01-06" } })).toBe(true);
    const news = { id: "n1", kind: "제도", text: "제도 바뀜", url: "https://example.com/a", day: "2026-01-06" };
    expect(sy.isMorning({ ...SAMPLE, changes: [news] })).toBe(true);
    expect(sy.isMorning({ ...SAMPLE, changes: [{ ...news, kind: "없음" }] })).toBe(false);
    expect(sy.isMorning({ ...SAMPLE, ranAt: "어제" })).toBe(false);
    expect(sy.isMorning(null)).toBe(false);
  });
});
