import { describe, expect, it } from "vitest";
import { CLEARED, fromRecords, isEntry, merge, toRecords, type Entry } from "./entries";
import { EMPTY_RECORDS } from "./types";

const e = (key: string, value: string | null, at: number): Entry => ({ key, value, at });

describe("merge", () => {
  it("나중에 누른 것을 따르고 순서에 상관없다", () => {
    const a = e("mark:x", "이상", 10);
    const b = e("mark:x", "정상", 20);
    expect(merge(merge({}, [a]), [b])).toEqual(merge(merge({}, [b]), [a]));
    expect(merge({}, [a, b])["mark:x"].value).toBe("정상");
  });

  it("나중에 지운 것도 이긴다", () => {
    const out = merge(merge({}, [e("tint", "1", 10)]), [e("tint", null, 20)]);
    expect(toRecords(out).tintBooked).toBe(false);
  });

  it("전부 지운 뒤에는 옛 기록이 되살아나지 않고 새로 누른 것은 남는다", () => {
    const wiped = merge(merge({}, [e("tint", "1", 10)]), [e(CLEARED, "1", 50)]);
    const out = merge(wiped, [e("mark:x", "이상", 40), e("mark:y", "정상", 60)]);
    expect(Object.keys(out).sort()).toEqual([CLEARED, "mark:y"]);
  });
});

describe("isEntry", () => {
  it("모르는 이름과 자유 글은 받지 않는다", () => {
    for (const bad of [e("vin", "1", 1), e("check:a b", "2026-12-24", 1), e("mark:x", "긁힘", 1), e("date:expected", "내일", 1), e("date:expected", "2027-02-30", 1), e(CLEARED, null, 1), e("tint", "1", -1), e("tint", "1", 1.5), null, 3])
      expect(isEntry(bad)).toBe(false);
  });
  it("쓰는 기록은 모두 받는다", () => {
    for (const ok of [e("date:expected", "2027-01-20", 1), e("check:a", "2026-12-24T00:00:00.000Z", 1), e("bought:mat", "", 1), e("bought:mat", "naver:1", 1), e("answer:item:새 후보:mat:x", "그대로", 1), e("tintPick", "b", 1), e("check:a", null, 1)])
      expect(isEntry(ok)).toBe(true);
  });
});

it("이전 형식을 옮기면 같은 기록이 나온다", () => {
  const old = { ...EMPTY_RECORDS, dates: { contract: "2026-01-02" }, checks: { a: "2026-01-03T00:00:00.000Z" }, bought: { mat: "" }, tintBooked: true, answers: { c: "그대로" as const } };
  expect(toRecords(fromRecords(old))).toEqual(old);
});
