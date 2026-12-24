import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import checklist from "../../../data/sample/checklist.json";
import morning from "../../../data/sample/morning.json";
import profile from "../../../data/sample/profile.json";
import type { DateKey, Item, Morning, Profile, Records } from "@/lib/types";
import { Home } from "./Home";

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
const morningSample = morning as unknown as Morning;
const profileSample = profile as unknown as Profile;

function empty(): Records {
  return { dates: {}, checks: {}, marks: {}, bought: {}, tintBooked: false, answers: {}, notes: {} };
}

function renderHome() {
  return render(<Home items={items} profile={profileSample} morning={morningSample} />);
}

beforeEach(() => {
  store.records = empty();
  store.today = "2026-01-10";
});

afterEach(() => {
  cleanup();
});

describe("Home", () => {
  it("실제 인도일과 예상일이 없으면 인도를 기다리는 중을 보이고 다음 할 일로 간다", () => {
    renderHome();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("인도를 기다리는 중");
    expect(screen.getByRole("link", { name: "지금 하기" })).toHaveAttribute("href", expect.stringMatching(/^\/todo\/sample-contract\/?$/));
    expect(screen.getByText("다음 할 일은 예시: 계약서 읽기입니다")).toBeInTheDocument();
  });

  it("휴대폰용 8단계 막대 글과 예상 인도일 입력 줄이 있다", () => {
    renderHome();
    expect(screen.getByText("8단계 중 1단계")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /예상 인도일 입력/ }).length).toBeGreaterThan(0);
  });

  it("예상일이 있으면 인도까지 남은 날을 보인다", () => {
    store.records.dates = { expected: "2026-01-15" };
    renderHome();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("인도까지 5일");
  });

  it("예상일이 오늘이면 오늘 인도받습니다", () => {
    store.records.dates = { expected: "2026-01-10" };
    renderHome();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("오늘 인도받습니다");
  });

  it("예상일이 지났으면 며칠 지났는지 보인다", () => {
    store.records.dates = { expected: "2026-01-08" };
    renderHome();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("예상일이 2일 지났습니다");
  });

  it("실제 인도일 뒤에는 인도한 지 며칠인지 보인다", () => {
    store.records.dates = { delivered: "2026-01-08" };
    renderHome();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("인도한 지 2일");
  });

  it("모두 끝나면 마쳤다는 글과 전체 보기만 보인다", () => {
    for (const item of items) {
      store.records.checks[item.id] = "2026-01-01T00:00:00.000Z";
      store.records.marks[item.id] = "정상";
      if (item.link) store.records.bought[item.link] = "a";
    }
    store.records.tintBooked = true;
    renderHome();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("지금 할 일을 모두 마쳤습니다");
    expect(screen.queryByRole("link", { name: "지금 하기" })).toBeNull();
    expect(screen.getByRole("link", { name: "전체 보기" })).toHaveAttribute("href", expect.stringMatching(/^\/todo\/?$/));
  });

  it("카드 세 장이 틴팅·인도 당일·충전 준비로 간다", () => {
    renderHome();
    expect(screen.getByRole("link", { name: /틴팅 추천 한 곳/ })).toHaveAttribute("href", expect.stringMatching(/^\/picks\/?$/));
    expect(screen.getByRole("link", { name: /인도 당일/ })).toHaveAttribute("href", expect.stringMatching(/^\/day\/?$/));
    expect(screen.getByRole("link", { name: /충전 준비/ })).toHaveAttribute("href", expect.stringMatching(/^\/todo\/sample-week\/?$/));
  });
});
