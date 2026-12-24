/** 화면이 쓰는 자료 형식. 파일 검사는 scripts/check_data.py 가 한다. */

export const STAGES = [
  "계약 직후",
  "차량 배정",
  "인도 준비",
  "결제·보험·등록",
  "인도 당일",
  "첫 주",
  "첫 달",
  "1년",
] as const;
export type Stage = (typeof STAGES)[number];

export type Source = { name: string; url: string; checkedAt: string };
export type DateKey = "contract" | "expected" | "delivered";
export type Part = "인도장" | "업체";

export type Profile = {
  contract: string;
  trim: "RWD" | "Long Range";
  tradeIn: "yes" | "no" | "undecided";
  charging: ("home" | "work" | "public")[];
  subsidy: "yes" | "no";
};

/** 실제로 찍은 사진. 무엇을 봐야 하는지 설명과 출처를 함께 적는다 */
export type Photo = { image: string; caption: string; source: Source };

export type Item = {
  id: string;
  stage: Stage;
  title: string;
  why: string;
  how: string[];
  prepare?: string[];
  importance: "필수" | "권장";
  basis: "공식" | "차주 경험";
  due?: { base: DateKey; days: number };
  /** 모든 조건이 맞아야 보인다. 값 중 하나라도 맞으면 그 조건은 맞은 것이다. */
  conditions?: { trim?: string[]; tradeIn?: string[]; charging?: string[]; subsidy?: string[] };
  /** 인도 당일 화면에서 이상/정상으로 확인하는 항목 */
  inspect?: { part: Part; order: number; look: string };
  /** 추천 화면으로 이어진다: "tint" 또는 물건 id */
  link?: string;
  sources: Source[];
  /** 그림 파일 이름. 자료 폴더의 img 에 있고 /item/ 으로 나간다 */
  image?: string;
  /** 실제 사진. 있으면 그림 대신 보인다 */
  photos?: Photo[];
};

export type Rule = {
  id: string;
  title: string;
  now: string;
  next: string;
  status: "확정" | "예고";
  note: string;
  basisDate: string;
  effective: string;
  sources: Source[];
};

export type Option = {
  id: string;
  name: string;
  priceWon: number;
  reviews: number;
  rating: number;
  verdict: string;
  note: string;
  source: Source;
  /** 상품 사진 파일 이름 */
  image?: string;
  /** 아침마다 값을 읽지 않는 곳. 자료 값으로 최저가를 견준다 */
  manual?: boolean;
};

/** 살 것 한 줄. 추천 화면 맨 위 「살 것」 구역에 단계별로 묶는다. */
export type Buy = {
  id: string;
  title: string;
  level: "꼭" | "확인 후" | "있으면 좋음";
  when: string;
  note: string;
  priceText?: string;
  /** "tint" 또는 물건 id. 있으면 버튼 대신 고르기 링크가 간다 */
  link?: string;
};

export type Picks = {
  checkedAt: string;
  tint: {
    id: string;
    name: string;
    /** 거리를 재는 기준: 「인도 장소에서」 */
    area: string;
    distance: string;
    priceWon: number;
    time: string;
    reasons: string[];
    caution: string;
    ask: string;
    backup: { id: string; name: string; priceWon: number; note: string };
    sources: Source[];
  };
  items: { id: string; title: string; must: string; options: Option[] }[];
  /** 없으면 물건 옆 칸을 그리지 않는다 */
  extra?: { title: string; priceWon: number; note: string };
  buys?: Buy[];
};

/** 아침 작업의 마지막 결과 */
export type Morning = {
  ranAt: string;
  /** 아직 지켜보는 갈래. 예약하거나 산 것은 빠진다 */
  active: ("후기" | "가격" | "제도")[];
  lastOk: { 후기?: string; 가격?: string; 제도?: string };
  /** prices[물건 id][상품 id] = 배송비 포함 가격 */
  prices: Record<string, Record<string, number>>;
  changes: {
    id: string;
    kind: "가격" | "최저가" | "추천 바꾸기" | "새 후보" | "새 업체" | "제도";
    text: string;
    url: string;
    day: string;
  }[];
};

export type Mark = "이상" | "정상";

/** 화면이 읽는 내 기록. 저장하는 모양은 entries.ts 의 Entry 다. */
export type Records = {
  dates: Partial<Record<DateKey, string>>;
  checks: Record<string, string>; // 항목 id -> 완료 시각(ISO)
  marks: Record<string, Mark>;
  bought: Record<string, string>; // 물건 id -> 산 상품 id
  tintBooked: boolean;
  /** 「바꾸기」로 고른 업체 id. 없으면 자료의 추천 */
  tintPick?: string;
  answers: Record<string, "그대로" | "바꾸기">; // Change.id -> 답
  /** 「이상」 항목의 메모. 정상으로 바꾸거나 숨겨도 지우지 않는다. */
  notes: Record<string, string>; // 항목 id -> 메모
};
export const EMPTY_RECORDS: Records = {
  dates: {},
  checks: {},
  marks: {},
  bought: {},
  tintBooked: false,
  answers: {},
  notes: {},
};
