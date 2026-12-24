import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import checklist from "../../../data/sample/checklist.json";
import profile from "../../../data/sample/profile.json";
import type { DateKey, Item, Profile, Records } from "@/lib/types";
import { Todo } from "./Todo";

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

describe("Todo", () => {
  it("조건에 맞지 않는 항목은 숨기고 맞는 항목은 보인다", () => {
    render(<Todo items={items} profile={{ ...profileSample, tradeIn: "no" }} />);
    expect(screen.queryByText("예시: 타던 차 정하기")).toBeNull();
  });

  it("조건에 맞는 항목은 보인다", () => {
    render(<Todo items={items} profile={profileSample} />);
    expect(screen.getByText("예시: 타던 차 정하기")).toBeInTheDocument();
  });

  it("체크 버튼을 누르면 완료로 바뀌고 개수가 바뀐다", () => {
    render(<Todo items={items} profile={profileSample} />);
    const button = screen.getByRole("button", { name: "예시: 계약서 읽기 완료" });
    expect(button).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText(/개 중 0개를 마쳤습니다/)).toBeInTheDocument();

    fireEvent.click(button);

    expect(screen.getByRole("button", { name: "예시: 계약서 읽기 완료" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText(/개 중 1개를 마쳤습니다/)).toBeInTheDocument();
  });

  it("인도 당일 확인 항목은 체크 단추 없이 그림으로 보이고 /day/ 에 연결된다", () => {
    render(<Todo items={items} profile={profileSample} />);
    expect(screen.queryByRole("button", { name: "예시: 앞쪽 완료" })).toBeNull();
    expect(screen.getByRole("link", { name: "예시: 앞쪽" })).toHaveAttribute("href", expect.stringMatching(/sample-out-1/));
    const line = screen.getByRole("link", { name: "인도 당일 확인 7개" });
    expect(line).toHaveAttribute("href", expect.stringMatching(/^\/day\/?$/));
  });

  it("기한이 지난 항목은 지남이라는 글과 함께 강조된다", () => {
    store.today = "2026-01-20";
    render(<Todo items={items} profile={profileSample} />);
    expect(screen.getByText(/필수 · 8일 지남/).className).toContain("text-bad");
  });

  it("그림이 있는 항목에만 작은 그림을 붙인다", () => {
    const { container } = render(<Todo items={items} profile={profileSample} />);
    const shown = [...container.querySelectorAll('li img[src^="/item/"]')].map((i) => i.getAttribute("src"));
    // 날짜, 매트, 인도 당일 두 곳
    expect(shown).toEqual(["/item/car.webp", "/item/mat.webp", "/item/car.webp", "/item/car.webp"]);
  });
});
