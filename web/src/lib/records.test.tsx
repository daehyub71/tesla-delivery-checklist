import { act, cleanup, renderHook } from "@testing-library/react";
import { renderToString } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { isDone, todayKst } from "./plan";
import { useRecords, useToday } from "./records";
import { EMPTY_RECORDS, type Item } from "./types";

const KEY = "tdc-records-v1";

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

  it("형식이 다른 JSON 은 맞는 칸만 살린다", () => {
    window.localStorage.setItem(KEY, JSON.stringify({ checks: 5, marks: { a: "이상" }, answers: { c: "??" }, tintBooked: true }));
    const { result } = renderHook(() => useRecords());
    expect(result.current.records.checks).toEqual({});
    expect(result.current.records.marks).toEqual({ a: "이상" });
    expect(result.current.records.answers).toEqual({});
    expect(result.current.records.tintBooked).toBe(true);
  });

  it("배열이나 null 같은 최상위 모양은 빈 기록", () => {
    window.localStorage.setItem(KEY, JSON.stringify([1, 2]));
    const { result } = renderHook(() => useRecords());
    expect(result.current.records).toEqual(EMPTY_RECORDS);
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

  it("toggle 은 켜고 끈다", () => {
    const { result } = renderHook(() => useRecords());
    act(() => result.current.toggle(todo("item-1")));
    expect(result.current.records.checks["item-1"]).toEqual(expect.any(String));
    act(() => result.current.toggle(todo("item-1")));
    expect(result.current.records.checks["item-1"]).toBeUndefined();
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
    const other = { ...EMPTY_RECORDS, checks: { from_other_tab: "2026-12-24T00:00:00Z" } };
    window.localStorage.setItem(KEY, JSON.stringify(other));
    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: KEY, newValue: JSON.stringify(other) }));
    });
    expect(result.current.records.checks.from_other_tab).toBe("2026-12-24T00:00:00Z");
  });
});

describe("getSnapshot 같은 참조", () => {
  it("바뀐 것이 없으면 다시 그려도 같은 객체를 준다 (무한 렌더 없음)", () => {
    window.localStorage.setItem(KEY, JSON.stringify({ checks: { a: "x" } }));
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
