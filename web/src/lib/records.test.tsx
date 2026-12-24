import { act, cleanup, renderHook } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Entry } from "./entries";
import {
  applyServer,
  clearAll,
  onChange,
  exportRecords,
  importRecords,
  unsentEntries,
  useRecords,
  useToday,
} from "./records";
import { isDone, todayKst } from "./plan";
import { EMPTY_RECORDS, type Item } from "./types";

const KEY = "tdc-entries-v2";
const OLD_KEY = "tdc-records-v1";

/** 새 저장 형식 원문을 만든다. */
function v2(entries: Entry[], unsent: string[] = []): string {
  return JSON.stringify({ entries: Object.fromEntries(entries.map((e) => [e.key, e])), unsent });
}

/** 저장된 줄 모음을 읽는다. */
function saved(): Record<string, Entry> {
  return JSON.parse(window.localStorage.getItem(KEY) ?? "{}").entries ?? {};
}

const row = (key: string, value: string | null, at = 1): Entry => ({ key, value, at });

/** 서버 그림 확인용: 첫 그림의 ready 와 날짜 값을 글자로 낸다. */
function ServerProbe() {
  const { ready, records } = useRecords();
  return <p>{`${ready}|${Object.keys(records.checks).length}`}</p>;
}

function DateProbe() {
  return <p>{`date:${useToday()}`}</p>;
}

beforeEach(() => {
  window.localStorage.clear();
});

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
  // 저장이 막혔던 시험이 남긴 임시 기록을 지운다.
  window.dispatchEvent(new StorageEvent("storage", { key: null }));
  window.localStorage.clear();
});

/** 시험용 할 일 */
const todo = (id: string, link?: string): Item => ({
  id,
  stage: "계약 직후",
  title: id,
  why: "",
  how: [],
  importance: "필수",
  basis: "공식",
  link,
  sources: [],
});

describe("useRecords 첫 그림과 저장값 읽기", () => {
  it("서버 그림에서는 빈 기록과 ready=false", () => {
    expect(renderToString(<ServerProbe />)).toContain("false|0");
  });

  it("깨진 JSON 은 빈 기록", () => {
    window.localStorage.setItem(KEY, "{not json");
    const { result } = renderHook(() => useRecords());
    expect(result.current.ready).toBe(true);
    expect(result.current.records).toEqual(EMPTY_RECORDS);
  });

  it("맞지 않는 줄은 버리고 맞는 줄만 살린다", () => {
    window.localStorage.setItem(
      KEY,
      v2([row("check:a", "2026-01-01T00:00:00.000Z"), row("mark:b", "??"), row("answer:c", "??"), row("tint", "1")]),
    );
    const { result } = renderHook(() => useRecords());
    expect(result.current.records.checks).toEqual({ a: "2026-01-01T00:00:00.000Z" });
    expect(result.current.records.marks).toEqual({});
    expect(result.current.records.answers).toEqual({});
    expect(result.current.records.tintBooked).toBe(true);
  });

  it("배열이나 entries 가 없는 모양은 빈 기록", () => {
    window.localStorage.setItem(KEY, JSON.stringify([1, 2]));
    const { result } = renderHook(() => useRecords());
    expect(result.current.records).toEqual(EMPTY_RECORDS);
  });
});

describe("이전 형식(v1) 옮기기", () => {
  it("v2 가 없고 v1 이 있으면 화면에 보이고, 전부 아직 안 보낸 것이다. v1 은 지우지 않는다", () => {
    window.localStorage.setItem(
      OLD_KEY,
      JSON.stringify({ dates: { contract: "2026-01-05" }, checks: { a: "2026-01-02T00:00:00.000Z" }, tintBooked: true }),
    );
    const { result } = renderHook(() => useRecords());
    expect(result.current.records.dates.contract).toBe("2026-01-05");
    expect(result.current.records.checks.a).toBe("2026-01-02T00:00:00.000Z");
    expect(result.current.records.tintBooked).toBe(true);
    expect(unsentEntries().map((e) => e.key).sort()).toEqual(["check:a", "date:contract", "tint"]);
    expect(window.localStorage.getItem(OLD_KEY)).not.toBeNull();
  });

  it("옮긴 뒤 누르면 v2 에 저장되고 v1 은 그대로", () => {
    window.localStorage.setItem(OLD_KEY, JSON.stringify({ checks: { a: "2026-01-02T00:00:00.000Z" } }));
    const { result } = renderHook(() => useRecords());
    act(() => result.current.toggle(todo("b")));
    expect(saved()["check:b"]?.value).toEqual(expect.any(String));
    expect(saved()["check:a"]?.value).toBe("2026-01-02T00:00:00.000Z");
    expect(window.localStorage.getItem(OLD_KEY)).not.toBeNull();
  });
});

describe("useRecords 표시 동작", () => {
  it("추천에서 예약한 것은 인도 전 할 일의 완료로 보이고, 할 일에서 끄면 예약도 풀린다", () => {
    const { result } = renderHook(() => useRecords());
    const book = todo("book", "tint");
    const visit = { ...todo("visit", "tint"), stage: "첫 주" as const };
    act(() => result.current.setTintBooked(true));
    expect(isDone(book, result.current.records)).toBe(true);
    expect(isDone(visit, result.current.records)).toBe(false);
    act(() => result.current.toggle(book));
    expect(result.current.records.tintBooked).toBe(false);
    expect(isDone(book, result.current.records)).toBe(false);
  });

  it("할 일에서 체크한 예약과 구매도 추천 화면에서 취소하면 풀린다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.toggle(todo("book", "tint")));
    act(() => result.current.toggle(todo("buy", "mat")));
    expect(isDone(todo("buy", "mat"), result.current.records)).toBe(true);
    act(() => result.current.setTintBooked(false));
    act(() => result.current.setBought("mat", null));
    expect(isDone(todo("book", "tint"), result.current.records)).toBe(false);
    expect(isDone(todo("buy", "mat"), result.current.records)).toBe(false);
  });

  it("산 물건을 할 일에서 끄면 구매 표시가 지워진다", () => {
    const { result } = renderHook(() => useRecords());
    const buy = todo("buy", "mat");
    act(() => result.current.setBought("mat", "a"));
    expect(isDone(buy, result.current.records)).toBe(true);
    act(() => result.current.toggle(buy));
    expect(result.current.records.bought.mat).toBeUndefined();
  });

  it("toggle 은 켜고 끈다. 끌 때도 줄은 남기고 값만 null", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.toggle(todo("item-1")));
    expect(result.current.records.checks["item-1"]).toEqual(expect.any(String));
    act(() => result.current.toggle(todo("item-1")));
    expect(result.current.records.checks["item-1"]).toBeUndefined();
    expect(saved()["check:item-1"]?.value).toBeNull();
  });

  it("같은 표시를 두 번 누르면 지워지고, 다른 표시는 바꾼다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.mark("look-1", "이상"));
    expect(result.current.records.marks["look-1"]).toBe("이상");
    act(() => result.current.mark("look-1", "정상"));
    expect(result.current.records.marks["look-1"]).toBe("정상");
    act(() => result.current.mark("look-1", "정상"));
    expect(result.current.records.marks["look-1"]).toBeUndefined();
  });

  it("setDate 는 null 이면 지운다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setDate("delivered", "2027-01-10"));
    expect(result.current.records.dates.delivered).toBe("2027-01-10");
    act(() => result.current.setDate("delivered", null));
    expect(result.current.records.dates.delivered).toBeUndefined();
  });

  it("저장된 값은 다음 열람에도 남는다", () => {
    const first = renderHook(() => useRecords());
    act(() => first.result.current.toggle(todo("keep")));
    first.unmount();
    const second = renderHook(() => useRecords());
    expect(second.result.current.records.checks.keep).toEqual(expect.any(String));
  });

  it("저장이 막혀도 화면은 바뀐 기록을 보인다", () => {
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("quota exceeded");
    });
    const { result } = renderHook(() => useRecords());
    expect(() => act(() => result.current.toggle(todo("blocked")))).not.toThrow();
    expect(result.current.records.checks.blocked).toEqual(expect.any(String));
  });

  it("다른 탭의 storage 이벤트로 기록을 다시 읽는다", () => {
    const { result } = renderHook(() => useRecords());
    expect(result.current.records.checks).toEqual({});
    const other = v2([row("check:from_other_tab", "2026-12-24T00:00:00Z", 5)]);
    window.localStorage.setItem(KEY, other);
    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: KEY, newValue: other }));
    });
    expect(result.current.records.checks.from_other_tab).toBe("2026-12-24T00:00:00Z");
  });

  it("바꾸기 직전에 다른 탭이 쓴 것을 읽고 합친다", () => {
    const { result } = renderHook(() => useRecords());
    window.localStorage.setItem(KEY, v2([row("check:other", "2026-01-03T00:00:00.000Z", 9)]));
    act(() => result.current.toggle(todo("mine")));
    expect(result.current.records.checks.other).toBe("2026-01-03T00:00:00.000Z");
    expect(result.current.records.checks.mine).toEqual(expect.any(String));
  });
});

describe("바꾸기와 되돌리기", () => {
  it("setTintPick 은 고른 업체를 저장하고 null 이면 지운다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setTintPick("backup-shop"));
    expect(result.current.records.tintPick).toBe("backup-shop");
    act(() => result.current.setTintPick(null));
    expect(result.current.records.tintPick).toBeUndefined();
  });

  it("맞지 않는 업체 id 는 저장하지 않는다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setTintPick("나쁜 id"));
    expect(result.current.records.tintPick).toBeUndefined();
  });
});

describe("getSnapshot 같은 참조", () => {
  it("바뀐 것이 없으면 다시 그려도 같은 객체를 준다 (무한 렌더 없음)", () => {
    window.localStorage.setItem(KEY, v2([row("check:a", "2026-01-02T00:00:00.000Z")]));
    const { result, rerender } = renderHook(() => useRecords());
    const first = result.current.records;
    rerender();
    rerender();
    expect(result.current.records).toBe(first);
  });

  it("빈 저장소에서도 같은 참조를 준다", () => {
    const { result, rerender } = renderHook(() => useRecords());
    const first = result.current.records;
    rerender();
    expect(result.current.records).toBe(first);
  });
});

describe("내보내기와 불러오기", () => {
  it("내보내기 글은 앱 이름과 버전과 줄을 담고, 전부 지운 줄은 넣지 않는다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setDate("contract", "2026-01-05"));
    act(() => clearAll());
    act(() => result.current.setDate("expected", "2026-02-01"));
    const out = JSON.parse(exportRecords());
    expect(out.app).toBe("tesla-delivery-checklist");
    expect(out.version).toBe(1);
    expect(out.entries.map((e: Entry) => e.key)).toEqual(["date:expected"]);
  });

  it("다른 기기의 내보내기를 불러오면 지금 시각으로 다시 찍고 개수를 돌려준다", () => {
    const file = JSON.stringify({
      app: "tesla-delivery-checklist",
      version: 1,
      entries: [row("tint", "1", 3), row("cleared", "1", 4), row("date:contract", "2026-01-05", 2), { bogus: 1 }],
    });
    expect(importRecords(file)).toBe(2);
    const { result } = renderHook(() => useRecords());
    expect(result.current.records.tintBooked).toBe(true);
    expect(result.current.records.dates.contract).toBe("2026-01-05");
    expect(saved()["tint"]?.at).toBeGreaterThan(3);
    expect(saved()["cleared"]).toBeUndefined();
  });

  it("형식이 틀린 파일은 기록 파일이 아니라는 오류", () => {
    expect(() => importRecords("{not json")).toThrow("기록 파일이 아닙니다");
    expect(() => importRecords(JSON.stringify({ app: "other", version: 1, entries: [] }))).toThrow("기록 파일이 아닙니다");
    expect(() => importRecords(JSON.stringify({ app: "tesla-delivery-checklist", version: 2, entries: [] }))).toThrow(
      "기록 파일이 아닙니다",
    );
  });

  it("전부 지우기는 이전 기록을 모두 없애고 지운 줄을 아직 안 보낸 것으로 둔다", () => {
    window.localStorage.setItem(KEY, v2([row("check:a", "x")]));
    const { result } = renderHook(() => useRecords());
    act(() => clearAll());
    expect(result.current.records).toEqual(EMPTY_RECORDS);
    expect(unsentEntries().map((e) => e.key)).toEqual(["cleared"]);
  });
});

describe("서버 응답 합치기 applyServer", () => {
  it("보내는 사이에 바뀌지 않은 줄은 서버 것을 따른다(서버 시각이 낮아도)", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setDate("contract", "2026-01-05"));
    const sent = unsentEntries();
    act(() => applyServer([row("date:contract", "2026-03-03", 1)], sent));
    expect(result.current.records.dates.contract).toBe("2026-03-03");
    expect(unsentEntries()).toEqual([]);
  });

  it("보내는 사이 새로 누른 줄은 지키고 아직 안 보낸 것으로 남긴다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setDate("contract", "2026-01-05"));
    const sent = unsentEntries();
    act(() => result.current.setDate("contract", "2026-01-09"));
    act(() => applyServer([row("date:contract", "2026-01-05", 1)], sent));
    expect(result.current.records.dates.contract).toBe("2026-01-09");
    expect(unsentEntries().map((e) => e.key)).toEqual(["date:contract"]);
  });

  it("두 기기가 같은 줄을 바꿨으면 시각이 더 큰 쪽이 남는다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setDate("contract", "2026-01-05"));
    const sent = unsentEntries();
    act(() => applyServer([row("date:contract", "2026-05-05", 9_999_999_999_999)], sent));
    expect(result.current.records.dates.contract).toBe("2026-05-05");
  });

  it("다른 기기에서 전부 지웠으면 이미 올렸던 줄도 버린다", () => {
    act(() => applyServer([row("check:b", "2026-01-04T00:00:00.000Z", 5)], []));
    const { result } = renderHook(() => useRecords());
    expect(result.current.records.checks.b).toBe("2026-01-04T00:00:00.000Z");
    act(() => applyServer([], []));
    expect(result.current.records.checks.b).toBeUndefined();
  });
});

describe("useToday", () => {
  it("서버 그림에서는 빈 문자열", () => {
    expect(renderToString(<DateProbe />)).toContain("date:</p>");
  });

  it("클라이언트에서는 한국 날짜", () => {
    const { result } = renderHook(() => useToday());
    expect(result.current).toBe(todayKst());
    expect(result.current).toMatch(/^\d{4}-\d{2}-\d{2}$/);
  });
});

describe("setNote 메모", () => {
  it("다듬어 저장하고 빈 글이면 지운다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setNote("a", "  흠집 있음  "));
    expect(result.current.records.notes).toEqual({ a: "흠집 있음" });
    expect(saved()["note:a"]?.value).toBe("흠집 있음");

    act(() => result.current.setNote("a", "   "));
    expect(result.current.records.notes).toEqual({});
    expect(saved()["note:a"]?.value).toBeNull();
  });

  it("200자까지만 받는다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setNote("a", "나".repeat(250)));
    expect(result.current.records.notes.a).toHaveLength(200);
  });

  it("지금 값과 같으면 아무것도 하지 않는다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setNote("a", "같음"));
    const listener = vi.fn();
    const off = onChange(listener);
    act(() => result.current.setNote("a", "같음"));
    act(() => result.current.setNote("b", null));
    off();
    expect(listener).not.toHaveBeenCalled();
  });

  it("정상으로 바꿔도 메모는 남는다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.setNote("a", "메모"));
    act(() => result.current.mark("a", "이상"));
    act(() => result.current.mark("a", "정상"));
    expect(result.current.records.notes.a).toBe("메모");
  });

  it("옛 형식에는 메모가 없어 빈 것으로 읽는다", () => {
    window.localStorage.setItem(OLD_KEY, JSON.stringify({ checks: { a: "2026-01-02T00:00:00.000Z" } }));
    const { result } = renderHook(() => useRecords());
    expect(result.current.records.notes).toEqual({});
  });
});
