import { describe, expect, it } from "vitest";
import {
  addDays,
  baseDates,
  currentStage,
  daysBetween,
  dueDate,
  dueLabel,
  isDone,
  nextItem,
  stageProgress,
  todayKst,
  visibleItems,
} from "./plan";
import type { Item, Profile, Records, Stage } from "./types";
import { EMPTY_RECORDS } from "./types";

const profile: Profile = {
  contract: "2026-12-01",
  trim: "RWD",
  tradeIn: "no",
  charging: ["home"],
  subsidy: "yes",
};

/** 시험용 항목. 실제 업체·가격은 쓰지 않는다. */
function item(id: string, stage: Stage, over: Partial<Item> = {}): Item {
  return {
    id,
    stage,
    title: id,
    why: "",
    how: [],
    importance: "필수",
    basis: "공식",
    sources: [],
    ...over,
  };
}

function withChecks(...ids: string[]): Records {
  return { ...EMPTY_RECORDS, checks: Object.fromEntries(ids.map((id) => [id, "2026-12-01T00:00:00Z"])) };
}

describe("todayKst", () => {
  it("UTC 14:59 은 아직 같은 한국 날짜", () => {
    expect(todayKst(new Date("2026-12-24T14:59:59Z"))).toBe("2026-12-24");
  });

  it("UTC 15:00 은 다음 날 한국 날짜", () => {
    expect(todayKst(new Date("2026-12-24T15:00:00Z"))).toBe("2026-12-25");
  });

  it("연말 경계도 맞는다", () => {
    expect(todayKst(new Date("2026-12-31T15:00:00Z"))).toBe("2027-01-01");
  });
});

describe("addDays / daysBetween", () => {
  it("월말을 넘긴다", () => {
    expect(addDays("2026-12-31", 1)).toBe("2027-01-01");
    expect(addDays("2026-01-31", 30)).toBe("2026-03-02");
  });

  it("윤년 2월을 맞춘다", () => {
    expect(addDays("2024-02-28", 1)).toBe("2024-02-29");
    expect(addDays("2024-03-01", -1)).toBe("2024-02-29");
    expect(daysBetween("2024-02-28", "2024-03-01")).toBe(2);
  });

  it("평년 2월을 맞춘다", () => {
    expect(addDays("2025-02-28", 1)).toBe("2025-03-01");
    expect(daysBetween("2026-02-28", "2026-03-01")).toBe(1);
  });

  it("음수 차이는 지난 날짜", () => {
    expect(daysBetween("2026-12-24", "2026-12-21")).toBe(-3);
  });
});

describe("visibleItems", () => {
  it("조건이 없으면 보인다", () => {
    const items = [item("a", "계약 직후")];
    expect(visibleItems(items, profile)).toHaveLength(1);
  });

  it("트림·충전·보조금 조건이 안 맞으면 빠진다", () => {
    const items = [
      item("trim-lr", "계약 직후", { conditions: { trim: ["Long Range"] } }),
      item("charge-work", "계약 직후", { conditions: { charging: ["work"] } }),
      item("subsidy-no", "계약 직후", { conditions: { subsidy: ["no"] } }),
      item("charge-home", "계약 직후", { conditions: { charging: ["work", "home"] } }),
    ];
    expect(visibleItems(items, profile).map((i) => i.id)).toEqual(["charge-home"]);
  });

  it("여러 조건은 모두 맞아야 보인다", () => {
    const items = [item("both", "계약 직후", { conditions: { trim: ["RWD"], tradeIn: ["yes"] } })];
    expect(visibleItems(items, profile)).toEqual([]);
  });

  it("빈 배열 조건은 제한하지 않는다", () => {
    const items = [item("empty", "계약 직후", { conditions: { trim: [] } })];
    expect(visibleItems(items, profile)).toHaveLength(1);
  });
});

describe("baseDates", () => {
  it("기록이 없으면 계약일은 프로필 값, 나머지는 비어 있다", () => {
    expect(baseDates(profile, EMPTY_RECORDS)).toEqual({ contract: "2026-12-01" });
  });

  it("기록된 계약일이 프로필보다 우선한다", () => {
    const r: Records = { ...EMPTY_RECORDS, dates: { contract: "2026-11-20" } };
    expect(baseDates(profile, r).contract).toBe("2026-11-20");
  });

  it("실제 인도일이 없으면 예상일로 대신하지 않는다", () => {
    const r: Records = { ...EMPTY_RECORDS, dates: { expected: "2027-01-10" } };
    const dates = baseDates(profile, r);
    expect(dates.expected).toBe("2027-01-10");
    expect(dates.delivered).toBeUndefined();
  });
});

describe("dueDate / dueLabel", () => {
  const byExpected = item("exp", "인도 준비", { due: { base: "expected", days: -3 } });
  const byContract = item("con", "계약 직후", { due: { base: "contract", days: 7 } });

  it("인도일이 없으면 expected/delivered 기준 항목은 기한 null", () => {
    expect(dueDate(byExpected, { contract: "2026-12-01" })).toBeNull();
    expect(dueLabel(byExpected, { contract: "2026-12-01" }, "2026-12-24")).toBeNull();
  });

  it("기준일에서 days 를 더한다", () => {
    expect(dueDate(byContract, { contract: "2026-12-25" })).toBe("2027-01-01");
  });

  it("오늘이 기한이면 오늘까지", () => {
    expect(dueLabel(byContract, { contract: "2026-12-24" }, "2026-12-31")).toBe("오늘까지");
  });

  it("기한이 남았으면 N일 남음, 지났으면 N일 지남", () => {
    expect(dueLabel(byContract, { contract: "2026-12-25" }, "2026-12-28")).toBe("4일 남음");
    expect(dueLabel(byContract, { contract: "2026-12-25" }, "2027-01-03")).toBe("2일 지남");
  });

  it("예상 인도일이 지났는데 실제 인도일이 없어도 죽지 않고 N일 지남", () => {
    // 예상일 12/21 - 3일 = 12/18 기한, 오늘 12/24 → 6일 지남
    const dates = { contract: "2026-12-01", expected: "2026-12-21" };
    expect(dueLabel(byExpected, dates, "2026-12-24")).toBe("6일 지남");
  });
});

describe("isDone", () => {
  it("일반 항목은 checks 로 완료를 본다", () => {
    expect(isDone(item("a", "계약 직후"), withChecks("a"))).toBe(true);
    expect(isDone(item("a", "계약 직후"), withChecks("b"))).toBe(false);
  });

  it("인도 점검 항목은 marks 로 완료를 본다", () => {
    const insp = item("look", "인도 당일", { inspect: { part: "인도장", order: 1, look: "" } });
    expect(isDone(insp, withChecks("look"))).toBe(false);
    expect(isDone(insp, { ...EMPTY_RECORDS, marks: { look: "정상" } })).toBe(true);
  });
});

describe("currentStage", () => {
  const items = [
    item("c1", "계약 직후"),
    item("a1", "차량 배정"),
    item("p1", "인도 준비"),
    item("d1", "결제·보험·등록"),
  ];

  it("실제 인도일 당일은 인도 당일", () => {
    const dates = { delivered: "2027-01-10" };
    expect(currentStage(EMPTY_RECORDS, dates, items, "2027-01-10")).toBe("인도 당일");
  });

  it("인도 후 1~7일은 첫 주, 8~30일은 첫 달, 31일부터는 1년", () => {
    const delivered = "2027-01-10";
    expect(currentStage(EMPTY_RECORDS, { delivered }, items, "2027-01-11")).toBe("첫 주");
    expect(currentStage(EMPTY_RECORDS, { delivered }, items, "2027-01-17")).toBe("첫 주");
    expect(currentStage(EMPTY_RECORDS, { delivered }, items, "2027-01-18")).toBe("첫 달");
    expect(currentStage(EMPTY_RECORDS, { delivered }, items, "2027-02-09")).toBe("첫 달");
    expect(currentStage(EMPTY_RECORDS, { delivered }, items, "2027-02-10")).toBe("1년");
  });

  it("예상 인도일이 오늘이면 인도 당일", () => {
    const dates = { expected: "2026-12-24" };
    expect(currentStage(EMPTY_RECORDS, dates, items, "2026-12-24")).toBe("인도 당일");
  });

  it("예상 인도일이 없으면 차량 배정보다 뒤로 가지 않는다", () => {
    // 계약 직후·차량 배정을 끝내도 인도 준비는 보이지 않는다.
    const r = withChecks("c1", "a1");
    expect(currentStage(r, {}, items, "2026-12-24")).toBe("차량 배정");
  });

  it("예상 인도일이 있으면 필수가 남은 첫 단계", () => {
    const r = withChecks("c1", "a1");
    expect(currentStage(r, { expected: "2027-01-05" }, items, "2026-12-24")).toBe("인도 준비");
  });

  it("모두 끝났으면 인도 당일", () => {
    const r = withChecks("c1", "a1", "p1", "d1");
    expect(currentStage(r, {}, items, "2026-12-24")).toBe("인도 당일");
  });
});

describe("nextItem", () => {
  it("인도 뒤에는 못 한 인도 전 일보다 지금 단계가 먼저이고, 기한이 같으면 필수가 먼저다", () => {
    const list = [
      item("before", "결제·보험·등록", { due: { base: "expected", days: -14 } }),
      item("nice", "첫 주", { importance: "권장", due: { base: "delivered", days: 1 } }),
      item("must", "첫 주", { due: { base: "delivered", days: 1 } }),
    ];
    const dates = { expected: "2026-12-20", delivered: "2026-12-22" };
    expect(nextItem(list, EMPTY_RECORDS, dates, "2026-12-24")?.id).toBe("must");
    expect(nextItem(list, withChecks("must", "nice"), dates, "2026-12-24")?.id).toBe("before");
  });

  it("인도일이 없으면 계약 직후 필수 항목을 고른다", () => {
    const items = [
      item("late", "인도 준비", { due: { base: "expected", days: -3 } }),
      item("c-rec", "계약 직후", { importance: "권장" }),
      item("c-req", "계약 직후"),
    ];
    const next = nextItem(items, EMPTY_RECORDS, { contract: "2026-12-01" }, "2026-12-24");
    expect(next?.id).toBe("c-req");
  });

  it("기한이 7일 안이면 단계와 상관없이 먼저 온다", () => {
    const items = [
      item("c-req", "계약 직후"),
      item("soon", "첫 주", { due: { base: "delivered", days: 2 } }),
    ];
    const dates = { contract: "2026-12-01", delivered: "2026-12-23" };
    // 인도 25일 뒤 기한 = 12/25, 오늘 12/24 → 1일 남음
    expect(nextItem(items, EMPTY_RECORDS, dates, "2026-12-24")?.id).toBe("soon");
  });

  it("예상 인도일이 지나 기한이 지났어도 죽지 않고 고른다", () => {
    const items = [item("late", "인도 준비", { due: { base: "expected", days: -3 } })];
    const dates = { contract: "2026-12-01", expected: "2026-12-21" };
    expect(nextItem(items, EMPTY_RECORDS, dates, "2026-12-24")?.id).toBe("late");
  });

  it("모두 끝냈으면 null", () => {
    const items = [item("a", "계약 직후"), item("b", "차량 배정", { importance: "권장" })];
    expect(nextItem(items, withChecks("a", "b"), {}, "2026-12-24")).toBeNull();
  });

  it("인도 점검 항목은 인도 당일이 아니면 고르지 않는다", () => {
    const insp = item("look", "인도 당일", { inspect: { part: "인도장", order: 1, look: "" } });
    const dates = { delivered: "2027-01-01" };
    expect(nextItem([insp], EMPTY_RECORDS, dates, "2027-01-02")).toBeNull();
    expect(nextItem([insp], EMPTY_RECORDS, dates, "2027-01-01")?.id).toBe("look");
  });
});

describe("stageProgress", () => {
  it("visibleItems 로 거른 목록만 센다", () => {
    const all = [
      item("trim-lr", "계약 직후", { conditions: { trim: ["Long Range"] } }),
      item("c-req", "계약 직후"),
      item("c-done", "계약 직후"),
    ];
    const shown = visibleItems(all, profile);
    const progress = stageProgress(shown, withChecks("c-done"));
    const first = progress.find((p) => p.stage === "계약 직후");
    expect(first?.items.map((i) => i.id)).toEqual(["c-req", "c-done"]);
    expect(first?.done).toBe(1);
  });

  it("8단계를 순서대로 준다", () => {
    expect(stageProgress([], EMPTY_RECORDS).map((p) => p.stage)).toHaveLength(8);
  });
});
