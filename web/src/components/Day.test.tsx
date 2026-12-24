import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { Day } from "@/components/Day";
import type { Item } from "@/lib/types";
import checklistJson from "../../../data/sample/checklist.json";

// 시험 자료는 data/sample 만 쓴다
const ITEMS = checklistJson as unknown as Item[];
const EXTERIOR = ITEMS.filter((i) => i.inspect?.part === "외관").sort(
  (a, b) => (a.inspect?.order ?? 0) - (b.inspect?.order ?? 0),
);

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  cleanup();
});

function rowOf(item: Item): HTMLElement {
  return screen.getByText(`${item.inspect?.order}. ${item.title}`).closest("li") as HTMLElement;
}

describe("Day", () => {
  it("외관 탭을 기본으로 보이고 진행 수를 알려 준다", () => {
    render(<Day items={ITEMS} />);
    expect(screen.getByRole("heading", { level: 1, name: "외관 확인" })).toBeInTheDocument();
    expect(screen.getByText(`번호를 따라 한 바퀴, 0 / ${EXTERIOR.length} 완료`)).toBeInTheDocument();
  });

  it("이상과 정상을 누르면 상태가 바뀌고 같은 것을 다시 누르면 지운다", () => {
    render(<Day items={ITEMS} />);
    const row = rowOf(EXTERIOR[0]);
    const bad = within(row).getByRole("button", { name: "이상" });
    const ok = within(row).getByRole("button", { name: "정상" });

    fireEvent.click(bad);
    expect(bad).toHaveAttribute("aria-pressed", "true");
    expect(ok).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("이상 1곳. 수락하기 전에 사진과 함께 앱에 접수하세요")).toBeInTheDocument();
    expect(screen.getByText(`번호를 따라 한 바퀴, 1 / ${EXTERIOR.length} 완료`)).toBeInTheDocument();

    fireEvent.click(within(row).getByRole("button", { name: "정상" }));
    expect(within(row).getByRole("button", { name: "정상" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByText(/이상 1곳/)).not.toBeInTheDocument();

    fireEvent.click(within(row).getByRole("button", { name: "정상" }));
    expect(within(row).getByRole("button", { name: "정상" })).toHaveAttribute("aria-pressed", "false");
  });

  it("방법을 누르면 확인 방법이 펼쳐진다", () => {
    render(<Day items={ITEMS} />);
    const row = rowOf(EXTERIOR[0]);
    const toggle = within(row).getByRole("button", { name: /방법$/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(within(row).getByText(EXTERIOR[0].how[0])).toBeInTheDocument();
  });

  it("탭은 화살표 키로 옮겨 가고 선택과 포커스가 함께 움직인다", () => {
    render(<Day items={ITEMS} />);
    const tabs = screen.getAllByRole("tab");
    expect(tabs).toHaveLength(3);
    tabs[0].focus();

    fireEvent.keyDown(tabs[0], { key: "ArrowRight" });
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    expect(document.activeElement).toBe(tabs[1]);
    expect(screen.getByRole("heading", { level: 1, name: "실내 확인" })).toBeInTheDocument();

    fireEvent.keyDown(tabs[1], { key: "ArrowLeft" });
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
  });

  it("외관 항목이 적어도 깨지지 않는다", () => {
    render(<Day items={EXTERIOR.slice(0, 2)} />);
    expect(screen.getByText("번호를 따라 한 바퀴, 0 / 2 완료")).toBeInTheDocument();
  });
});
