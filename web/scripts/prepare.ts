/** 자료를 web/generated 로 복사한다. TDC_DATA=mine 이면 실제 자료를 읽는다. */
import { copyFileSync, existsSync, mkdirSync } from "node:fs";
import { homedir } from "node:os";
import path from "node:path";

const root = path.resolve(__dirname, "../..");
const mine = process.env.TDC_DATA === "mine";
const from = path.join(root, mine ? "private/data" : "data/sample");
const out = path.join(root, "web/generated");
mkdirSync(out, { recursive: true });
for (const name of ["checklist", "rules", "picks", "profile"])
  copyFileSync(path.join(from, `${name}.json`), path.join(out, `${name}.json`));

const home = process.env.TDC_HOME ?? path.join(homedir(), ".cache/tesla-delivery-checklist/morning");
const latest = path.join(home, "latest.json");
if (mine && !existsSync(latest)) throw new Error("아침 작업 결과(latest.json)가 없습니다");
copyFileSync(mine ? latest : path.join(from, "morning.json"), path.join(out, "morning.json"));
console.log(mine ? "실제 자료로 준비함" : "예시 자료로 준비함");
