import { act, cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { Day } from "@/components/Day";
import type { Entry } from "@/lib/entries";
import type { Item } from "@/lib/types";
import checklistJson from "../../../data/sample/checklist.json";

// 시험 자료는 data/sample 만 쓴다
const ITEMS = checklistJson as unknown as Item[];
const SITE = ITEMS.filter((i) => i.inspect?.part === "인도장").sort(
  (a, b) => (a.inspect?.order ?? 0) - (b.inspect?.order ?? 0),
);

const KEY = "tdc-entries-v2";

/** 저장된 메모 줄의 값(없으면 undefined) */
function savedNote(id: string): string | null | undefined {
  const entries = JSON.parse(localStorage.getItem(KEY) ?? "{}").entries as Record<string, Entry> | undefined;
  return entries?.[`note:${id}`]?.value;
}

/** 다른 기기가 쓴 메모(이상 표시는 그대로 둔다)를 저장소에 넣는다 */
function otherDeviceNote(id: string, value: string, at: number): void {
  const entries = {
    [`mark:${id}`]: { key: `mark:${id}`, value: "이상", at: 1 },
    [`note:${id}`]: { key: `note:${id}`, value, at },
  };
  localStorage.setItem(KEY, JSON.stringify({ entries, unsent: [] }));
}

/** 이상을 누르고 메모 칸을 돌려준다 */
function openNote(item: Item): HTMLTextAreaElement {
  fireEvent.click(within(rowOf(item)).getByRole("button", { name: "이상" }));
  return within(rowOf(item)).getByLabelText("메모") as HTMLTextAreaElement;
}

beforeEach(() => {
  localStorage.clear();
});

afterEach(() => {
  cleanup();
});

function rowOf(item: Item): HTMLElement {
  // 요약의 이상 목록에도 같은 글이 있으니 위쪽 목록의 것을 쓴다
  return screen.getAllByText(`${item.inspect?.order}. ${item.title}`)[0].closest("li") as HTMLElement;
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

  it("메모 칸은 이상인 줄에만 보이고 placeholder 를 가진다", () => {
    render(<Day items={ITEMS} />);
    const row = rowOf(SITE[0]);
    expect(within(row).queryByLabelText("메모")).not.toBeInTheDocument();
    const box = openNote(SITE[0]);
    expect(box).toHaveAttribute("placeholder", "어디에 어떤 흠이 있는지");
    expect(box).toHaveAttribute("maxLength", "200");
    expect(within(rowOf(SITE[1])).queryByLabelText("메모")).not.toBeInTheDocument();
  });

  it("멈추면(blur) 저장하고 다시 그려도 남아 있다", () => {
    const { unmount } = render(<Day items={ITEMS} />);
    fireEvent.change(openNote(SITE[0]), { target: { value: "  운전석 문 흠집  " } });
    fireEvent.blur(within(rowOf(SITE[0])).getByLabelText("메모"));
    expect(savedNote(SITE[0].id)).toBe("운전석 문 흠집");
    unmount();

    render(<Day items={ITEMS} />);
    // 이상 표시는 저장돼 있으므로 누르지 않는다(누르면 지워진다)
    expect(within(rowOf(SITE[0])).getByLabelText("메모")).toHaveValue("운전석 문 흠집");
  });

  it("입력을 멈추고 600ms 뒤에 저장한다", async () => {
    render(<Day items={ITEMS} />);
    fireEvent.change(openNote(SITE[0]), { target: { value: "뒤 범퍼" } });
    expect(savedNote(SITE[0].id)).toBeUndefined();
    await waitFor(() => expect(savedNote(SITE[0].id)).toBe("뒤 범퍼"));
  });

  it("바로 화면을 지워도(unmount) 쓰던 글이 저장된다", () => {
    const { unmount } = render(<Day items={ITEMS} />);
    fireEvent.change(openNote(SITE[0]), { target: { value: "창문 얼룩" } });
    unmount();
    expect(savedNote(SITE[0].id)).toBe("창문 얼룩");
  });

  it("숨길 때(visibilitychange 로 hidden) 쓰던 글이 저장된다", () => {
    render(<Day items={ITEMS} />);
    fireEvent.change(openNote(SITE[0]), { target: { value: "보닛" } });
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "hidden" });
    fireEvent(document, new Event("visibilitychange"));
    Object.defineProperty(document, "visibilityState", { configurable: true, value: "visible" });
    expect(savedNote(SITE[0].id)).toBe("보닛");
  });

  it("비우면 메모 기록도 지워진다", () => {
    render(<Day items={ITEMS} />);
    fireEvent.change(openNote(SITE[0]), { target: { value: "흠" } });
    fireEvent.blur(within(rowOf(SITE[0])).getByLabelText("메모"));
    fireEvent.change(within(rowOf(SITE[0])).getByLabelText("메모"), { target: { value: "   " } });
    fireEvent.blur(within(rowOf(SITE[0])).getByLabelText("메모"));
    expect(savedNote(SITE[0].id)).toBeNull();
  });

  it("정상으로 바꿔 메모 칸을 숨겨도 기록은 남고, 다시 이상을 누르면 보인다", () => {
    render(<Day items={ITEMS} />);
    fireEvent.change(openNote(SITE[0]), { target: { value: "남는 글" } });
    fireEvent.blur(within(rowOf(SITE[0])).getByLabelText("메모"));
    fireEvent.click(within(rowOf(SITE[0])).getByRole("button", { name: "정상" }));
    expect(within(rowOf(SITE[0])).queryByLabelText("메모")).not.toBeInTheDocument();
    expect(savedNote(SITE[0].id)).toBe("남는 글");
    expect(openNote(SITE[0])).toHaveValue("남는 글");
  });

  it("쓰는 중에 바깥에서 기록이 와도 쓰던 글이 유지된다", () => {
    render(<Day items={ITEMS} />);
    const box = openNote(SITE[0]);
    fireEvent.change(box, { target: { value: "쓰는 중" } });
    otherDeviceNote(SITE[0].id, "다른 기기", Date.now() + 5000);
    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: KEY }));
    });
    expect(within(rowOf(SITE[0])).getByLabelText("메모")).toHaveValue("쓰는 중");
  });

  it("바깥 기록은 편집 중이 아닐 때 따른다", () => {
    render(<Day items={ITEMS} />);
    openNote(SITE[0]);
    otherDeviceNote(SITE[0].id, "다른 기기", 9e12);
    act(() => {
      window.dispatchEvent(new StorageEvent("storage", { key: KEY }));
    });
    expect(within(rowOf(SITE[0])).getByLabelText("메모")).toHaveValue("다른 기기");
  });

  it("모두 확인하면 요약에 정상 개수를 보인다", () => {
    render(<Day items={ITEMS} />);
    for (const item of SITE) fireEvent.click(within(rowOf(item)).getByRole("button", { name: "정상" }));
    expect(screen.getByRole("heading", { level: 2, name: "확인을 마쳤습니다" })).toBeInTheDocument();
    expect(screen.getByText(`${SITE.length}곳 모두 정상입니다`)).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
  });

  it("모두 확인하고 이상이 있으면 요약에 이상 목록과 메모와 복사 버튼을 보인다", () => {
    render(<Day items={ITEMS} />);
    openNote(SITE[0]);
    fireEvent.change(within(rowOf(SITE[0])).getByLabelText("메모"), { target: { value: "왼쪽 흠" } });
    fireEvent.blur(within(rowOf(SITE[0])).getByLabelText("메모"));
    for (const item of SITE.slice(1)) fireEvent.click(within(rowOf(item)).getByRole("button", { name: "정상" }));
    expect(screen.getByText("이상 1곳")).toBeInTheDocument();
    const list = within(screen.getByRole("list", { name: "이상 목록" }));
    expect(list.getByText(`${SITE[0].inspect?.order}. ${SITE[0].title}`)).toBeInTheDocument();
    expect(within(screen.getByRole("list", { name: "이상 목록" })).getByText("왼쪽 흠")).toBeInTheDocument();
    expect(screen.getByText("앱에서 수락하기 전에 현장 직원에게 말하세요")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "내용 복사" })).toHaveClass("min-h-11");
  });

  it("내용 복사는 정해진 글을 클립보드에 넣고 버튼 글을 바꾼다", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText } });
    render(<Day items={ITEMS} />);
    openNote(SITE[0]);
    fireEvent.change(within(rowOf(SITE[0])).getByLabelText("메모"), { target: { value: "메모" } });
    fireEvent.blur(within(rowOf(SITE[0])).getByLabelText("메모"));
    fireEvent.click(within(rowOf(SITE[1])).getByRole("button", { name: "이상" }));
    for (const item of SITE.slice(2)) fireEvent.click(within(rowOf(item)).getByRole("button", { name: "정상" }));

    fireEvent.click(screen.getByRole("button", { name: "내용 복사" }));
    const expected = `[인도장에서] 이상 2곳\n${SITE[0].inspect?.order}. ${SITE[0].title}: 메모\n${SITE[1].inspect?.order}. ${SITE[1].title}`;
    await waitFor(() => expect(writeText).toHaveBeenCalledWith(expected));
    expect(await screen.findByRole("button", { name: "복사했습니다" })).toBeInTheDocument();

    fireEvent.click(within(rowOf(SITE[1])).getByRole("button", { name: "정상" }));
    expect(screen.getByRole("button", { name: "내용 복사" })).toBeInTheDocument();
  });

  it("복사가 실패하면 실패 글을 보인다", async () => {
    Object.defineProperty(navigator, "clipboard", { configurable: true, value: { writeText: vi.fn().mockRejectedValue(new Error("no")) } });
    render(<Day items={ITEMS} />);
    fireEvent.click(within(rowOf(SITE[0])).getByRole("button", { name: "이상" }));
    for (const item of SITE.slice(1)) fireEvent.click(within(rowOf(item)).getByRole("button", { name: "정상" }));
    fireEvent.click(screen.getByRole("button", { name: "내용 복사" }));
    expect(await screen.findByRole("button", { name: "복사하지 못했습니다" })).toBeInTheDocument();
  });
});
