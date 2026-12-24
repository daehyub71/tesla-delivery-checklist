import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { Rules } from "@/components/Rules";
import type { Rule } from "@/lib/types";
import rulesJson from "../../../data/sample/rules.json";

// 시험 자료는 data/sample 만 쓴다
const RULES = rulesJson as unknown as Rule[];

afterEach(() => {
  cleanup();
});

describe("Rules", () => {
  it("예고가 있으면 남은 수를 알린다", () => {
    render(<Rules rules={RULES} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("내년에바뀌는 것");
    expect(screen.getByText("예고 1개는 아직 바뀔 수 있습니다")).toBeInTheDocument();
  });

  it("예고가 없으면 모두 확정됐다고 알린다", () => {
    const confirmed = RULES.map((r) => ({ ...r, status: "확정" as const }));
    render(<Rules rules={confirmed} />);
    expect(screen.getByText("모두 확정됐습니다")).toBeInTheDocument();
  });

  it("칸마다 이름, 현재와 다음 값, 확정 여부, 시행일, 근거를 보인다", () => {
    render(<Rules rules={RULES} />);
    const rule = RULES[0];
    expect(screen.getByRole("heading", { level: 2, name: rule.title })).toBeInTheDocument();
    expect(screen.getByText(`${rule.now}에서`)).toBeInTheDocument();
    expect(screen.getAllByText(rule.next)[0]).toBeInTheDocument();
    expect(screen.getByText("예고")).toBeInTheDocument();
    expect(screen.getByText("확정")).toBeInTheDocument();
    expect(screen.getAllByText(`언제부터 ${rule.effective}`)).toHaveLength(RULES.length);
    expect(screen.getAllByText(`${rule.sources[0].checkedAt} 확인`).length).toBeGreaterThan(0);

    const link = screen.getAllByRole("link", { name: rule.sources[0].name })[0];
    expect(link).toHaveAttribute("href", rule.sources[0].url);
    expect(link).toHaveAttribute("target", "_blank");
    expect(link).toHaveAttribute("rel", expect.stringContaining("noreferrer"));
  });
});
