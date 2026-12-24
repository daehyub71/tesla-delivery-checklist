import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BuyList } from "@/components/BuyList";
import type { Buy } from "@/lib/types";

// 시험 자료는 지어낸 예시만 쓴다
const BUYS: Buy[] = [
  { id: "b-check", title: "예시 확인 물건", level: "확인 후", when: "계약 직후", note: "예시 설명 둘" },
  { id: "b-must", title: "예시 필수 물건", level: "꼭", when: "인도 전", note: "예시 설명 하나", priceText: "예시 가격 글" },
  { id: "b-nice", title: "예시 매트 물건", level: "있으면 좋음", when: "첫 주", note: "예시 설명 셋", link: "mat" },
  { id: "b-tint", title: "예시 틴팅 물건", level: "꼭", when: "인도 전", note: "예시 설명 넷", link: "tint" },
];

afterEach(() => {
  cleanup();
});

function renderList(over: Partial<Parameters<typeof BuyList>[0]> = {}) {
  const setBought = vi.fn();
  render(<BuyList buys={BUYS} bought={{}} tintBooked={false} setBought={setBought} {...over} />);
  return { setBought };
}

describe("BuyList", () => {
  it("제목 살 것 아래 단계 순서대로 묶음을 나눈다", () => {
    renderList();
    expect(screen.getByRole("heading", { level: 2, name: "살 것" })).toBeInTheDocument();
    const groups = screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent);
    expect(groups).toEqual(["꼭", "확인 후", "있으면 좋음"]);
  });

  it("빈 묶음은 그리지 않고, 살 것이 없으면 구역 자체가 없다", () => {
    renderList({ buys: [BUYS[0]] });
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual(["확인 후"]);

    cleanup();
    renderList({ buys: [] });
    expect(screen.queryByRole("heading", { name: "살 것" })).not.toBeInTheDocument();
  });

  it("한 줄에 이름, 시기, 설명, 가격 글을 보인다", () => {
    renderList();
    const row = screen.getByText("예시 필수 물건").closest("li") as HTMLElement;
    expect(within(row).getByText("인도 전")).toBeInTheDocument();
    expect(within(row).getByText("예시 설명 하나")).toBeInTheDocument();
    expect(within(row).getByText("예시 가격 글")).toBeInTheDocument();
  });

  it("link 가 있으면 샀어요 버튼 대신 고르기 링크를 준다", () => {
    renderList();
    const link = screen.getByRole("link", { name: "예시 매트 물건 고르기" });
    expect(link).toHaveAttribute("href", "#mat");
    expect(screen.getByRole("link", { name: "예시 틴팅 물건 고르기" })).toHaveAttribute("href", "#tint");
    expect(screen.queryByRole("button", { name: /예시 매트 물건/ })).not.toBeInTheDocument();
  });

  it("틴팅을 예약했으면 예약함 글자만 보인다", () => {
    renderList({ tintBooked: true });
    expect(screen.getByText("예약함")).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "예시 틴팅 물건 고르기" })).not.toBeInTheDocument();
  });

  it("물건을 샀으면 샀음 글자를 보인다", () => {
    renderList({ bought: { mat: "a" } });
    expect(screen.getByText("샀음")).toBeInTheDocument();
  });

  it("link 가 없는 물건은 샀어요를 누르면 물건 id 로 기록한다", () => {
    const { setBought } = renderList();
    const button = screen.getByRole("button", { name: "예시 필수 물건 샀어요" });
    fireEvent.click(button);
    expect(setBought).toHaveBeenLastCalledWith("b-must", "b-must");
  });

  it("샀음 상태에서 취소를 누르면 기록을 지운다", () => {
    const { setBought } = renderList({ bought: { "b-check": "b-check" } });
    expect(screen.getByText("샀음")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "예시 확인 물건 취소" }));
    expect(setBought).toHaveBeenLastCalledWith("b-check", null);
  });
});
