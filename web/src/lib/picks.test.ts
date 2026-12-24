import { describe, expect, it } from "vitest";
import { man, morningStatus, openChanges, pricedOptions, won } from "./picks";
import type { Morning, Picks } from "./types";

/** 시험용 상품. 실제 업체·가격은 쓰지 않는다. */
function opt(id: string, priceWon: number) {
  return { id, name: id, priceWon, reviews: 0, rating: 0, verdict: "", note: "", source: { name: "", url: "", checkedAt: "" } };
}

function pickItem(id: string, options: ReturnType<typeof opt>[]): Picks["items"][number] {
  return { id, title: id, must: "", options };
}

function morning(over: Partial<Morning> = {}): Morning {
  return { ranAt: "2026-12-23T22:00:00Z", active: ["후기", "가격"], lastOk: {}, prices: {}, changes: [], ...over };
}

describe("won / man", () => {
  it("원 단위는 세 자리마다 쉼표", () => {
    expect(won(77000)).toBe("77,000원");
    expect(won(1234567)).toBe("1,234,567원");
    expect(won(0)).toBe("0원");
  });

  it("만 단위로 나뉘면 만 원", () => {
    expect(man(870000)).toBe("87만 원");
    expect(man(1000000)).toBe("100만 원");
  });

  it("만으로 안 나뉘면 won 과 같다", () => {
    expect(man(1234567)).toBe(won(1234567));
    expect(man(77000)).toBe("77,000원");
  });
});

describe("pricedOptions", () => {
  it("빈 목록은 빈 배열", () => {
    expect(pricedOptions(pickItem("x", []), morning())).toEqual([]);
  });

  it("오늘 값으로 바꾸고 싼 순으로 정렬한다", () => {
    const item = pickItem("x", [opt("a", 200000), opt("b", 190000)]);
    const m = morning({ prices: { x: { a: 185000, b: 195000 } } });
    const res = pricedOptions(item, m);
    expect(res.map((o) => o.id)).toEqual(["a", "b"]);
    expect(res[0].nowWon).toBe(185000);
    expect(res[0].stale).toBe(false);
    expect(res[0].lowest).toBe(true);
    expect(res[1].lowest).toBe(false);
  });

  it("오늘 값이 없는 상품은 자료 값과 stale 표시, 최저가가 되지 않는다", () => {
    // c 는 자료 값이 가장 싸지만 오늘 값이 없다.
    const item = pickItem("x", [opt("a", 200000), opt("b", 190000), opt("c", 100000)]);
    const m = morning({ prices: { x: { a: 185000, b: 195000 } } });
    const res = pricedOptions(item, m);
    const c = res.find((o) => o.id === "c");
    expect(c?.stale).toBe(true);
    expect(c?.nowWon).toBe(100000);
    expect(c?.lowest).toBe(false);
    expect(res.filter((o) => o.lowest).map((o) => o.id)).toEqual(["a"]);
  });

  it("손으로 확인하는 상품은 오늘 값이 없어도 최저가를 견준다", () => {
    const byHand = { ...opt("c", 100000), manual: true };
    const item = pickItem("x", [opt("a", 200000), byHand]);
    const res = pricedOptions(item, morning({ prices: { x: { a: 185000 } } }));
    expect(res.filter((o) => o.lowest).map((o) => o.id)).toEqual(["c"]);
    expect(res[0].stale).toBe(true);
  });

  it("가격이 같으면 최저가는 하나만", () => {
    const item = pickItem("x", [opt("a", 185000), opt("b", 185000)]);
    const m = morning({ prices: { x: { a: 185000, b: 185000 } } });
    const res = pricedOptions(item, m);
    expect(res.filter((o) => o.lowest)).toHaveLength(1);
  });

  it("오늘 값이 하나도 없으면 최저가 표시는 빈 값이 아닌 자료 값 중 하나", () => {
    const item = pickItem("x", [opt("a", 200000), opt("b", 190000)]);
    const res = pricedOptions(item, morning());
    expect(res.every((o) => o.stale)).toBe(true);
    expect(res.filter((o) => o.lowest).map((o) => o.id)).toEqual(["b"]);
  });
});

describe("morningStatus", () => {
  const today = "2026-12-24";

  it("둘 다 오늘 성공이면 한국 시각과 '달라진 점 없음'", () => {
    // 12/23 22:00 UTC = 12/24 07:00 KST
    const m = morning({ lastOk: { 후기: today, 가격: today } });
    expect(morningStatus(m, today, m.changes.length)).toEqual({ ok: true, text: "오늘 07:00 확인, 달라진 점 없음" });
  });

  it("바뀐 점이 있으면 개수를 쓴다", () => {
    const change = { id: "c1", kind: "가격" as const, text: "", url: "", day: today };
    const m = morning({ lastOk: { 후기: today, 가격: today }, changes: [change, { ...change, id: "c2" }] });
    expect(morningStatus(m, today, m.changes.length).text).toBe("오늘 07:00 확인, 달라진 점 2개");
  });

  it("예약을 마친 갈래는 실패로 보지 않는다", () => {
    const m = morning({ active: ["가격"], lastOk: { 후기: "2026-12-01", 가격: today } });
    expect(morningStatus(m, today, 0).ok).toBe(true);
    expect(morningStatus(morning({ active: [] }), today, 0).ok).toBe(true);
  });

  it("예약과 구매를 마치고 제도만 남았어도 오늘 성공이면 오늘 시각을 쓴다", () => {
    const m = morning({ active: ["제도"], lastOk: { 제도: today } });
    expect(morningStatus(m, today, 0)).toEqual({ ok: true, text: "오늘 07:00 확인, 달라진 점 없음" });
  });

  it("제도만 실패하면 제도의 마지막 확인일", () => {
    const m = morning({ active: ["후기", "제도"], lastOk: { 후기: today, 제도: "2026-12-20" } });
    expect(morningStatus(m, today, 0)).toEqual({ ok: false, text: "오늘은 확인하지 못했습니다. 마지막 확인 12월 20일" });
  });

  it("후기만 실패하면 후기의 마지막 확인일", () => {
    const m = morning({ lastOk: { 후기: "2026-12-23", 가격: today } });
    expect(morningStatus(m, today, m.changes.length)).toEqual({ ok: false, text: "오늘은 확인하지 못했습니다. 마지막 확인 12월 23일" });
  });

  it("가격만 실패하면 가격의 마지막 확인일", () => {
    const m = morning({ lastOk: { 후기: today, 가격: "2026-12-22" } });
    expect(morningStatus(m, today, m.changes.length)).toEqual({ ok: false, text: "오늘은 확인하지 못했습니다. 마지막 확인 12월 22일" });
  });

  it("둘 다 기록이 없으면 아직 확인하지 못함", () => {
    expect(morningStatus(morning(), today, 0)).toEqual({ ok: false, text: "아직 확인하지 못했습니다." });
  });
});

describe("openChanges", () => {
  it("답하지 않은 변화만 남긴다", () => {
    const base = { kind: "가격" as const, text: "", url: "", day: "2026-12-24" };
    const m = morning({ changes: [{ ...base, id: "a" }, { ...base, id: "b" }] });
    const open = openChanges(m, { answers: { a: "그대로" } });
    expect(open.map((c) => c.id)).toEqual(["b"]);
  });
});
