import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Picks } from "@/components/Picks";
import type { Morning, Picks as PicksData } from "@/lib/types";
import morningJson from "../../../data/sample/morning.json";
import picksJson from "../../../data/sample/picks.json";

// 시험 자료는 data/sample 만 쓴다
const PICKS = picksJson as unknown as PicksData;
const MORNING = morningJson as unknown as Morning;
const TODAY = "2026-01-06";

/** 저장된 줄 모음 */
function savedEntries(): Record<string, { value: string | null }> {
  return JSON.parse(localStorage.getItem("tdc-entries-v2") ?? "{}").entries ?? {};
}

beforeEach(() => {
  localStorage.clear();
  // 아침 작업 파일이 없는 화면을 흉내 낸다(화면은 받은 자료를 쓴다)
  vi.stubGlobal("fetch", vi.fn(async () => ({ status: 404 })));
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

describe("Picks", () => {
  it("제목과 틴팅 예약 버튼을 보인다", () => {
    render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("여기에맡기세요");
    expect(screen.getByRole("button", { name: "예약했어요" })).toBeInTheDocument();
    expect(screen.getByText(`예약이 찼으면 ${PICKS.tint.backup.name}`)).toBeInTheDocument();
  });

  it("추천 바꾸기 변화에 바꾸기로 답하면 목록에서 사라지고 추천을 바꾼 안내가 남는다", () => {
    const withChange: Morning = {
      ...MORNING,
      changes: [{ id: "c1", kind: "추천 바꾸기", text: "샘플 추천을 바꿔야 합니다", url: "https://example.com/guide", day: TODAY }],
    };
    render(<Picks picks={PICKS} morning={withChange} today={TODAY} />);
    expect(screen.getByText("샘플 추천을 바꿔야 합니다")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "바꾸기" }));

    expect(screen.queryByText("샘플 추천을 바꿔야 합니다")).not.toBeInTheDocument();
    expect(screen.getByText("추천을 바꿨습니다")).toBeInTheDocument();
    expect(savedEntries()["answer:c1"]?.value).toBe("바꾸기");
  });

  it("가격 변화는 확인했어요 하나만 있고, 누르면 목록에서 사라진다", () => {
    const withPrice: Morning = {
      ...MORNING,
      changes: [{ id: "p1", kind: "가격", text: "샘플 가격이 바뀌었습니다", url: "https://example.com/guide", day: TODAY }],
    };
    render(<Picks picks={PICKS} morning={withPrice} today={TODAY} />);
    expect(screen.queryByRole("button", { name: "바꾸기" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "확인했어요" }));
    expect(screen.queryByText("샘플 가격이 바뀌었습니다")).not.toBeInTheDocument();
  });

  it("바꾸기 뒤에는 백업 업체를 보이고, 되돌리기로 원래 추천으로 돌아간다", () => {
    const withChange: Morning = {
      ...MORNING,
      changes: [{ id: "c2", kind: "추천 바꾸기", text: "추천 교체", url: "https://example.com/g", day: TODAY }],
    };
    const { unmount } = render(<Picks picks={PICKS} morning={withChange} today={TODAY} />);
    fireEvent.click(screen.getByRole("button", { name: "바꾸기" }));
    expect(savedEntries().tintPick?.value).toBe(PICKS.tint.backup.id);
    expect(screen.getByRole("heading", { level: 2, name: PICKS.tint.backup.name })).toBeInTheDocument();
    expect(screen.queryByText("고른 이유와 물어볼 말")).not.toBeInTheDocument();
    expect(screen.getByText(`예약이 찼으면 ${PICKS.tint.name}`)).toBeInTheDocument();
    unmount();

    render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    expect(screen.getByRole("heading", { level: 2, name: PICKS.tint.backup.name })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "원래 추천으로 되돌리기" }));
    expect(screen.getByRole("heading", { level: 2, name: PICKS.tint.name })).toBeInTheDocument();
    expect(savedEntries().tintPick?.value).toBeNull();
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
    expect(savedEntries().tint?.value).toBe("1");

    fireEvent.click(screen.getByRole("button", { name: "취소" }));
    expect(screen.getByRole("button", { name: "예약했어요" })).toBeInTheDocument();
  });

  it("샀어요를 누르면 샀습니다 한 줄로 접히고 취소로 되돌린다", () => {
    // 물건이 여럿이므로 시험은 첫 물건(mat) 안에서만 본다
    const { container } = render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    const mat = within(container.querySelector("#mat") as HTMLElement);
    const buyButtons = mat.getAllByRole("button", { name: "샀어요" });
    const optionCount = PICKS.items[0].options.length;
    expect(buyButtons).toHaveLength(optionCount);

    fireEvent.click(buyButtons[0]);
    expect(screen.getByText(`${PICKS.items[0].title} 샀습니다`)).toBeInTheDocument();
    expect(mat.queryAllByRole("button", { name: "샀어요" })).toHaveLength(0);

    fireEvent.click(mat.getByRole("button", { name: "취소" }));
    expect(mat.getAllByRole("button", { name: "샀어요" })).toHaveLength(optionCount);
  });

  it("최저가 표시는 하나만 있고 사러 가기 링크는 새 창으로 연다", () => {
    const { container } = render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    expect(within(container.querySelector("#mat") as HTMLElement).getAllByText("최저가")).toHaveLength(1);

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

  it("새 업체와 제도 변화에는 https 주소면 자세히 보기 링크를 새 창으로 연다", () => {
    const news: Morning = {
      ...MORNING,
      changes: [
        { id: "k1", kind: "새 업체", text: "샘플 새 업체", url: "https://example.com/new", day: TODAY },
        { id: "k2", kind: "제도", text: "샘플 제도 바뀜", url: "https://example.com/rule", day: TODAY },
        { id: "k3", kind: "제도", text: "샘플 제도 나쁜 주소", url: "http://example.com/rule", day: TODAY },
        { id: "k4", kind: "가격", text: "샘플 가격", url: "https://example.com/price", day: TODAY },
      ],
    };
    render(<Picks picks={PICKS} morning={news} today={TODAY} />);
    const links = screen.getAllByRole("link", { name: "자세히 보기" });
    expect(links.map((a) => a.getAttribute("href"))).toEqual(["https://example.com/new", "https://example.com/rule"]);
    expect(links[0]).toHaveAttribute("target", "_blank");
    expect(links[0]).toHaveAttribute("rel", expect.stringContaining("noreferrer"));
  });

  it("살 것 구역을 물건 목록 위에 단계별로 보인다", () => {
    render(<Picks picks={PICKS} morning={MORNING} today={TODAY} />);
    const heading = screen.getByRole("heading", { level: 2, name: "살 것" });
    const firstItem = screen.getByRole("heading", { level: 2, name: `${PICKS.items[0].title} 고르기` });
    expect(heading.compareDocumentPosition(firstItem) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    const groups = within(heading.closest("section") as HTMLElement).getAllByRole("heading", { level: 3 });
    expect(groups.map((h) => h.textContent)).toEqual(["꼭", "확인 후", "있으면 좋음"]);
  });
});
