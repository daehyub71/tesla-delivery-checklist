import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { Day } from "@/components/Day";
import type { Item } from "@/lib/types";
import checklistJson from "../../../data/sample/checklist.json";

// 시험 자료는 data/sample 만 쓴다
const ITEMS = checklistJson as unknown as Item[];
const SITE = ITEMS.filter((i) => i.inspect?.part === "인도장").sort(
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
  it("인도장 탭을 기본으로 보이고 진행 수를 알려 준다", () => {
    render(<Day items={ITEMS} />);
    expect(screen.getByRole("heading", { level: 1, name: "인도장에서" })).toBeInTheDocument();
    expect(screen.getByText(`0 / ${SITE.length} 완료`)).toBeInTheDocument();
  });

  it("이상과 정상을 누르면 상태가 바뀌고 같은 것을 다시 누르면 지운다", () => {
    render(<Day items={ITEMS} />);
    const row = rowOf(SITE[0]);
    const bad = within(row).getByRole("button", { name: "이상" });
    const ok = within(row).getByRole("button", { name: "정상" });

    fireEvent.click(bad);
    expect(bad).toHaveAttribute("aria-pressed", "true");
    expect(ok).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByText("이상 1곳. 앱에서 수락하기 전에 현장 직원에게 말하세요")).toBeInTheDocument();
    expect(screen.getByText(`1 / ${SITE.length} 완료`)).toBeInTheDocument();

    fireEvent.click(within(row).getByRole("button", { name: "정상" }));
    expect(within(row).getByRole("button", { name: "정상" })).toHaveAttribute("aria-pressed", "true");
    expect(screen.queryByText(/이상 1곳/)).not.toBeInTheDocument();

    fireEvent.click(within(row).getByRole("button", { name: "정상" }));
    expect(within(row).getByRole("button", { name: "정상" })).toHaveAttribute("aria-pressed", "false");
  });

  it("방법을 누르면 확인 방법이 펼쳐진다", () => {
    render(<Day items={ITEMS} />);
    const row = rowOf(SITE[0]);
    const toggle = within(row).getByRole("button", { name: /방법/ });
    expect(toggle).toHaveAttribute("aria-expanded", "false");

    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(within(row).getByText(SITE[0].how[0])).toBeInTheDocument();
    const photo = SITE[0].photos?.[0];
    expect(within(row).getByRole("img", { name: photo?.caption })).toHaveAttribute("src", `/item/${photo?.image}`);
    expect(within(row).getByRole("link", { name: photo?.source.name })).toHaveAttribute("href", photo?.source.url);
  });

  it("탭은 화살표 키로 옮겨 가고 선택과 포커스가 함께 움직인다", () => {
    render(<Day items={ITEMS} />);
    const tabs = screen.getAllByRole("tab");
    expect(tabs).toHaveLength(2);
    tabs[0].focus();

    fireEvent.keyDown(tabs[0], { key: "ArrowRight" });
    expect(tabs[1]).toHaveAttribute("aria-selected", "true");
    expect(document.activeElement).toBe(tabs[1]);
    expect(screen.getByRole("heading", { level: 1, name: "틴팅 업체에서" })).toBeInTheDocument();

    fireEvent.keyDown(tabs[1], { key: "ArrowLeft" });
    expect(tabs[0]).toHaveAttribute("aria-selected", "true");
  });

  it("항목이 적어도 깨지지 않는다", () => {
    render(<Day items={SITE.slice(0, 2)} />);
    expect(screen.getByText("0 / 2 완료")).toBeInTheDocument();
  });

  it("업체에서 이상이 나오면 시공 전에 접수하라고 알려 준다", () => {
    render(<Day items={ITEMS} />);
    fireEvent.click(screen.getByRole("tab", { name: "틴팅 업체에서" }));
    fireEvent.click(screen.getAllByRole("button", { name: "이상" })[0]);
    expect(screen.getByRole("status")).toHaveTextContent(
      "이상 1곳. 시공을 멈추고 인도 다음 날 밤 11시 59분까지 테슬라 앱에 접수하세요",
    );
  });
});
