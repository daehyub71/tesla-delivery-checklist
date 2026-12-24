import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import checklist from "../../../data/sample/checklist.json";
import profile from "../../../data/sample/profile.json";
import type { DateKey, Item, Profile, Records } from "@/lib/types";
import { ItemDetail } from "./ItemDetail";

// 기록과 오늘 날짜는 시험에서 고정한다. localStorage 는 쓰지 않는다.
const store = vi.hoisted(() => ({
  records: {} as Records,
  today: "2026-01-10",
}));

vi.mock("@/lib/records", async () => {
  const React = await import("react");
  return {
    useToday: () => store.today,
    useRecords: () => {
      const [records, setRecords] = React.useState<Records>(store.records);
      const update = (fn: (r: Records) => Records) =>
        setRecords((prev) => {
          const next = fn(prev);
          store.records = next;
          return next;
        });
      return {
        records,
        ready: true,
        toggle: ({ id }: Item) =>
          update((r) => {
            const checks = { ...r.checks };
            if (id in checks) delete checks[id];
            else checks[id] = "2026-01-10T00:00:00.000Z";
            return { ...r, checks };
          }),
        mark: () => {},
        setDate: (key: DateKey, value: string | null) =>
          update((r) => {
            const dates = { ...r.dates };
            if (value) dates[key] = value;
            else delete dates[key];
            return { ...r, dates };
          }),
        setBought: () => {},
        setTintBooked: () => {},
        answer: () => {},
      };
    },
  };
});

const items = checklist as unknown as Item[];
const profileSample = profile as unknown as Profile;

function find(id: string): Item {
  const item = items.find((i) => i.id === id);
  if (!item) throw new Error(`샘플에 ${id} 가 없습니다`);
  return item;
}

function empty(): Records {
  return { dates: {}, checks: {}, marks: {}, bought: {}, tintBooked: false, answers: {}, notes: {} };
}

beforeEach(() => {
  store.records = empty();
  store.today = "2026-01-10";
});

afterEach(() => {
  cleanup();
});

describe("ItemDetail", () => {
  it("하는 방법을 번호 목록으로 보여 준다", () => {
    const item = find("sample-film");
    render(<ItemDetail item={item} profile={profileSample} />);
    const list = screen.getByRole("list", { name: "하는 방법" });
    expect(list.tagName).toBe("OL");
    expect(list.querySelectorAll("li")).toHaveLength(item.how.length);
  });

  it("근거는 새 창 링크로 확인 날짜와 함께 보여 준다", () => {
    render(<ItemDetail item={find("sample-film")} profile={profileSample} />);
    const link = screen.getByRole("link", { name: "예시 안내" });
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noreferrer"));
    expect(screen.getByText(/확인 2026-01-05/)).toBeInTheDocument();
  });

  it("추천 항목이면 추천 보기 링크가 있다", () => {
    render(<ItemDetail item={find("sample-film")} profile={profileSample} />);
    expect(screen.getByRole("link", { name: "추천 보기" })).toHaveAttribute("href", expect.stringMatching(/^\/picks\/?#tint$/));
  });

  it("완료 버튼을 누르면 완료 취소로 바뀐다", () => {
    render(<ItemDetail item={find("sample-date")} profile={profileSample} />);
    fireEvent.click(screen.getByRole("button", { name: "완료로 표시" }));
    expect(screen.getByRole("button", { name: "완료 취소" })).toBeInTheDocument();
  });

  it("인도 당일 확인 항목은 완료 버튼 대신 /day/ 로 가는 버튼이 있다", () => {
    render(<ItemDetail item={find("sample-out-1")} profile={profileSample} />);
    expect(screen.getByRole("link", { name: "인도 당일 확인하러 가기" })).toHaveAttribute("href", expect.stringMatching(/^\/day\/?$/));
    expect(screen.queryByRole("button", { name: /완료/ })).toBeNull();
  });

  it("그림이 있으면 보여 주고 없으면 자리도 만들지 않는다", () => {
    const { container, rerender } = render(<ItemDetail item={find("sample-date")} profile={profileSample} />);
    expect(container.querySelector("img")?.getAttribute("src")).toBe("/item/car.webp");
    expect(screen.getByText(/이해를 돕는 그림/)).toBeTruthy();
    rerender(<ItemDetail item={{ ...find("sample-date"), image: undefined }} profile={profileSample} />);
    expect(container.querySelector("img")).toBeNull();
    expect(screen.queryByText(/이해를 돕는 그림/)).toBeNull();
  });
});
