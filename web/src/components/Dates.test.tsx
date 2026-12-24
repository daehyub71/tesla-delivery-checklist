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
const sync = vi.hoisted(() => ({ state: "local" as string, unsent: 0 }));
const recordFns = vi.hoisted(() => ({
  clearAll: vi.fn(),
  importRecords: vi.fn(),
}));

vi.mock("@/lib/sync", () => ({
  useSync: () => ({ state: sync.state, unsent: sync.unsent }),
}));

vi.mock("@/lib/records", async () => {
  const React = await import("react");
  return {
    useToday: () => store.today,
    exportRecords: () => "{}",
    clearAll: recordFns.clearAll,
    importRecords: recordFns.importRecords,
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
        setTintPick: () => {},
        answer: () => {},
      };
    },
  };
});

const profileSample = profile as unknown as Profile;

function empty(): Records {
  return { dates: {}, checks: {}, marks: {}, bought: {}, tintBooked: false, answers: {}, notes: {} };
}

beforeEach(() => {
  store.records = empty();
  store.today = "2026-01-10";
  sync.state = "local";
  sync.unsent = 0;
  recordFns.clearAll.mockReset();
  recordFns.importRecords.mockReset();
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

  it("기록 관리 한 줄은 동기화 상태에 따라 바뀐다", () => {
    const { unmount } = render(<Dates profile={profileSample} />);
    expect(screen.getByText("이 브라우저에만 저장합니다")).toBeInTheDocument();
    unmount();
    sync.state = "synced";
    render(<Dates profile={profileSample} />);
    expect(screen.getByText("모든 기기에 저장했습니다")).toBeInTheDocument();
  });

  it("아직 못 올린 기록 수를 보인다", () => {
    sync.state = "offline";
    sync.unsent = 3;
    render(<Dates profile={profileSample} />);
    expect(screen.getByText("아직 올리지 못한 기록 3개")).toBeInTheDocument();
  });

  it("전부 지우기는 한 번 더 물어본 뒤에만 지운다", () => {
    render(<Dates profile={profileSample} />);
    fireEvent.click(screen.getByRole("button", { name: "전부 지우기" }));
    expect(screen.getByText("모든 기기의 기록을 지웁니다. 되돌릴 수 없습니다")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "취소" }));
    expect(recordFns.clearAll).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "전부 지우기" }));
    fireEvent.click(screen.getByRole("button", { name: "지우기" }));
    expect(recordFns.clearAll).toHaveBeenCalledTimes(1);
  });

  it("불러오기는 개수를 보이고, 기록 파일이 아니면 그 문구를 보인다", async () => {
    recordFns.importRecords.mockReturnValueOnce(3);
    render(<Dates profile={profileSample} />);
    const input = screen.getByLabelText("기록 파일");
    Object.defineProperty(input, "files", { value: [{ text: async () => "{}" }], configurable: true });
    fireEvent.change(input);
    expect(await screen.findByText("기록 3개를 불러왔습니다")).toBeInTheDocument();

    recordFns.importRecords.mockImplementationOnce(() => {
      throw new Error("기록 파일이 아닙니다");
    });
    Object.defineProperty(input, "files", { value: [{ text: async () => "x" }], configurable: true });
    fireEvent.change(input);
    expect(await screen.findByText("기록 파일이 아닙니다")).toBeInTheDocument();
  });
});
