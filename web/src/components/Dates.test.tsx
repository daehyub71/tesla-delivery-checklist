import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import profile from "../../../data/sample/profile.json";
import type { DateKey, Profile, Records } from "@/lib/types";
import { Dates } from "./Dates";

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
        toggle: () => {},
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

const profileSample = profile as unknown as Profile;

function empty(): Records {
  return { dates: {}, checks: {}, marks: {}, bought: {}, tintBooked: false, answers: {} };
}

beforeEach(() => {
  store.records = empty();
  store.today = "2026-01-10";
});

afterEach(() => {
  cleanup();
});

describe("Dates", () => {
  it("기록이 없으면 프로필의 계약일을 보여 준다", () => {
    render(<Dates profile={profileSample} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("내 날짜");
    expect(screen.getByLabelText("계약일")).toHaveValue("2026-01-05");
  });

  it("예상 인도일을 계약일보다 앞으로 넣으면 안내한다", () => {
    render(<Dates profile={profileSample} />);
    fireEvent.change(screen.getByLabelText("예상 인도일"), { target: { value: "2026-01-01" } });
    expect(screen.getByText(/계약일보다 빠릅니다/)).toBeInTheDocument();
  });

  it("지우기를 누르면 날짜가 비워진다", () => {
    store.records.dates = { expected: "2026-02-01" };
    render(<Dates profile={profileSample} />);
    expect(screen.getByLabelText("예상 인도일")).toHaveValue("2026-02-01");
    fireEvent.click(screen.getByRole("button", { name: "예상 인도일 지우기" }));
    expect(screen.getByLabelText("예상 인도일")).toHaveValue("");
  });
});
