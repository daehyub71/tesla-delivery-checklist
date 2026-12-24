import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it } from "vitest";
import { Picks } from "@/components/Picks";
import type { Morning, Picks as PicksData } from "@/lib/types";
import morningJson from "../../../data/sample/morning.json";
import picksJson from "../../../data/sample/picks.json";

// 시험 자료는 data/sample 만 쓴다
const PICKS = picksJson as unknown as PicksData;
const MORNING = morningJson as unknown as Morning;
const TODAY = "2026-01-06";

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  cleanup();
});

describe("Picks", () => {
  it("제목과 틴팅 예약 버튼을 보인다", () => {
    render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("여기에맡기세요");
    expect(screen.getByRole("button", { name: "예약했어요" })).toBeInTheDocument();
    expect(screen.getByText(`예약이 찼으면 ${PICKS.tint.backup.name}`)).toBeInTheDocument();
  });

  it("달라진 점에 답하면 목록에서 사라지고 안내가 남는다", () => {
    const withChange: Morning = {
      ...MORNING,
      changes: [{ id: "c1", kind: "가격", text: "샘플 가격이 바뀌었습니다", url: "https://example.com/guide", day: TODAY }],
    };
    render(<Picks picks={PICKS} morning={withChange} today={TODAY} />);
    expect(screen.getByText("샘플 가격이 바뀌었습니다")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "바꾸기" }));

    expect(screen.queryByText("샘플 가격이 바뀌었습니다")).not.toBeInTheDocument();
    expect(screen.getByText("바꾸기로 표시했습니다. 추천 자료는 다음에 함께 고칩니다")).toBeInTheDocument();
  });

  it("확인하지 않은 새 후보에는 바꾸기를 묻지 않는다", () => {
    const withFound: Morning = {
      ...MORNING,
      changes: [{ id: "n1", kind: "새 후보", text: "샘플 새 상품", url: "https://example.com/n", day: TODAY }],
    };
    render(<Picks picks={PICKS} morning={withFound} today={TODAY} />);
    expect(screen.queryByRole("button", { name: "바꾸기" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "그만 보기" }));
    expect(screen.queryByText("샘플 새 상품")).not.toBeInTheDocument();
  });

  it("아침 작업이 실패하면 수집 실패 글을 보인다", () => {
    const stale: Morning = {
      ...MORNING,
      ranAt: "2026-01-05T07:00:00+09:00",
      lastOk: { 후기: "2026-01-05", 가격: "2026-01-05" },
    };
    render(<Picks picks={PICKS} morning={stale} today={TODAY} />);
    expect(screen.getByText(/오늘은 확인하지 못했습니다/)).toBeInTheDocument();
  });

  it("예약했어요를 누르면 예약함과 취소가 보이고 기록에 남는다", () => {
    render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    fireEvent.click(screen.getByRole("button", { name: "예약했어요" }));

    expect(screen.getByText("예약함")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "취소" })).toBeInTheDocument();
    const saved = JSON.parse(localStorage.getItem("tdc-records-v1") ?? "{}");
    expect(saved.tintBooked).toBe(true);

    fireEvent.click(screen.getByRole("button", { name: "취소" }));
    expect(screen.getByRole("button", { name: "예약했어요" })).toBeInTheDocument();
  });

  it("샀어요를 누르면 샀습니다 한 줄로 접히고 취소로 되돌린다", () => {
    render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    const buyButtons = screen.getAllByRole("button", { name: "샀어요" });
    const optionCount = PICKS.items[0].options.length;
    expect(buyButtons).toHaveLength(optionCount);

    fireEvent.click(buyButtons[0]);
    expect(screen.getByText(`${PICKS.items[0].title} 샀습니다`)).toBeInTheDocument();
    expect(screen.queryAllByRole("button", { name: "샀어요" })).toHaveLength(0);

    fireEvent.click(screen.getByRole("button", { name: "취소" }));
    expect(screen.getAllByRole("button", { name: "샀어요" })).toHaveLength(optionCount);
  });

  it("최저가 표시는 하나만 있고 사러 가기 링크는 새 창으로 연다", () => {
    render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    expect(screen.getAllByText("최저가")).toHaveLength(1);

    const link = screen.getAllByRole("link", { name: "사러 가기" })[0];
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noreferrer"));
  });

  it("상품이 없으면 빈 목록 글을 보인다", () => {
    const empty: PicksData = { ...PICKS, items: [{ ...PICKS.items[0], options: [] }] };
    render(<Picks picks={empty} morning={MORNING} today={TODAY} />);
    expect(screen.getByText("조건에 맞는 상품을 찾지 못했습니다")).toBeInTheDocument();
  });

  it("상품 사진이 있는 상품에만 사진을 붙인다", () => {
    const { container } = render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    expect(container.querySelectorAll('li img[src="/item/mat.webp"]')).toHaveLength(2);
  });
});
