/** 빌드 때 복사해 둔 자료. 기본은 예시, TDC_DATA=mine 이면 실제 자료다. */
import checklist from "../../generated/checklist.json";
import morning from "../../generated/morning.json";
import picks from "../../generated/picks.json";
import profile from "../../generated/profile.json";
import rules from "../../generated/rules.json";
import type { Item, Morning, Picks, Profile, Rule } from "./types";

export const ITEMS = checklist as unknown as Item[];
export const RULES = rules as unknown as Rule[];
export const PICKS = picks as unknown as Picks;
export const PROFILE = profile as unknown as Profile;
export const MORNING = morning as unknown as Morning;
