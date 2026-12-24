/**
 * 요청자가 누구인지 가린다. 팀 로그인(Cloudflare Access) 토큰을 직접 검증하며,
 * 확인되지 않는 모든 경우는 거절(null)로 닫는다.
 */
import type { Env } from "./env";

/** person = 사람(구글 로그인), mac = 맥의 서비스 토큰. */
export type Who = "person" | "mac";

export type AuthEnv = Pick<Env, "ACCESS_TEAM" | "ACCESS_AUD" | "ACCESS_EMAIL" | "ACCESS_MAC_ID" | "LOCAL">;

/** 공개 키 목록을 이 시간 동안 쓴다. */
const KEY_TTL_MS = 60 * 60 * 1000;
/** 모르는 kid 로 다시 받는 간격의 최소. */
const REFETCH_GAP_MS = 60 * 1000;
/** nbf 검사 여유. */
const NBF_SKEW_MS = 60 * 1000;
const TEAM_PATTERN = /^[a-z0-9-]+$/i;

type Jwk = JsonWebKey & { kid?: string };

let keyCache: { team: string; keys: Jwk[]; at: number } | null = null;

/** 시험용: 공개 키 캐시를 비운다. */
export function clearKeyCache(): void {
  keyCache = null;
}

function isRecord(x: unknown): x is Record<string, unknown> {
  return typeof x === "object" && x !== null && !Array.isArray(x);
}

function base64UrlBytes(s: string): Uint8Array {
  const b64 = s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=");
  return Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
}

function decodeJsonPart(part: string): unknown {
  return JSON.parse(new TextDecoder().decode(base64UrlBytes(part)));
}

async function fetchKeys(team: string): Promise<Jwk[]> {
  const res = await fetch(`https://${team}.cloudflareaccess.com/cdn-cgi/access/certs`);
  if (!res.ok) throw new Error("certs");
  const body: unknown = await res.json();
  if (!isRecord(body) || !Array.isArray(body.keys)) throw new Error("certs");
  return body.keys as Jwk[];
}

/** 캐시에서 kid 의 키를 찾고, 없으면 1분에 한 번까지 다시 받는다. */
async function findKey(team: string, kid: string, now: number): Promise<Jwk | null> {
  const cached = keyCache;
  if (cached && cached.team === team && now - cached.at < KEY_TTL_MS) {
    const hit = cached.keys.find((k) => k.kid === kid);
    if (hit) return hit;
    if (now - cached.at < REFETCH_GAP_MS) return null;
  }
  const keys = await fetchKeys(team);
  keyCache = { team, keys, at: now };
  return keys.find((k) => k.kid === kid) ?? null;
}

/** RS256 서명과 주장(iss · aud · exp · nbf)을 확인한다. 통과하면 주장을 돌려준다. */
async function verifyJwt(
  token: string,
  team: string,
  aud: string,
  now: number,
): Promise<Record<string, unknown> | null> {
  if (!TEAM_PATTERN.test(team)) return null;
  const parts = token.split(".");
  if (parts.length !== 3) return null;
  const [headerPart, payloadPart, signaturePart] = parts;

  const header = decodeJsonPart(headerPart);
  if (!isRecord(header) || header.alg !== "RS256" || typeof header.kid !== "string") return null;
  const payload = decodeJsonPart(payloadPart);
  if (!isRecord(payload)) return null;

  const jwk = await findKey(team, header.kid, now);
  if (!jwk) return null;
  const key = await crypto.subtle.importKey(
    "jwk",
    jwk,
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" },
    false,
    ["verify"],
  );
  const signed = new TextEncoder().encode(`${headerPart}.${payloadPart}`);
  const valid = await crypto.subtle.verify(
    "RSASSA-PKCS1-v1_5",
    key,
    new Uint8Array(base64UrlBytes(signaturePart)),
    signed,
  );
  if (!valid) return null;

  if (payload.iss !== `https://${team}.cloudflareaccess.com`) return null;
  const audiences = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  if (!audiences.includes(aud)) return null;
  if (typeof payload.exp !== "number" || now >= payload.exp * 1000) return null;
  if (payload.nbf !== undefined) {
    if (typeof payload.nbf !== "number" || payload.nbf * 1000 > now + NBF_SKEW_MS) return null;
  }
  return payload;
}

/**
 * 주장으로 역할을 정한다. 로그인 정책이 넓게 잘못 잡혀도 등록한 메일과 토큰만 통과한다.
 * 이메일이 있으면 사람, 이메일 없이 이름만 있으면 서비스 토큰(맥)이다.
 */
function roleOf(claims: Record<string, unknown>, email: string, macId: string): Who | null {
  if (typeof claims.email === "string") return claims.email.toLowerCase() === email.toLowerCase() ? "person" : null;
  return claims.email === undefined && claims.common_name === macId ? "mac" : null;
}

/**
 * 요청자를 가린다. 설정 네 가지(ACCESS_TEAM · AUD · EMAIL · MAC_ID)가 모두 있으면 토큰을 검증하고,
 * 하나도 없고 LOCAL=1 이면 로컬 주소에서만 역할 머리글로 연다. 그 밖은 모두 null.
 *
 * @param request 들어온 요청.
 * @param env 팀 · 로컬 설정.
 * @param now 현재 시각(밀리초). 시험에서 바꾼다.
 * @returns 역할, 확인되지 않으면 null.
 */
export async function identify(
  request: Request,
  env: AuthEnv,
  now: number = Date.now(),
): Promise<Who | null> {
  try {
    const team = env.ACCESS_TEAM;
    const aud = env.ACCESS_AUD;
    const email = env.ACCESS_EMAIL;
    const macId = env.ACCESS_MAC_ID;
    if (team && aud && email && macId) {
      const token = request.headers.get("Cf-Access-Jwt-Assertion");
      if (!token) return null;
      const claims = await verifyJwt(token, team, aud, now);
      return claims ? roleOf(claims, email, macId) : null;
    }
    if (!team && !aud && !email && !macId && env.LOCAL === "1") {
      const host = new URL(request.url).hostname;
      if (host !== "127.0.0.1" && host !== "localhost") return null;
      return request.headers.get("x-local-role") === "mac" ? "mac" : "person";
    }
    return null;
  } catch {
    // 어떤 오류든 거절한다. 토큰 내용은 기록하지 않는다.
    return null;
  }
}
