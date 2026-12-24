// @vitest-environment node
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { clearKeyCache, identify, type AuthEnv } from "./auth";

const TEAM = "myteam";
const ISS = `https://${TEAM}.cloudflareaccess.com`;
const AUD = "test-aud-0001";
const NOW = 1_800_000_000_000;
const ACCESS: AuthEnv = {
  ACCESS_TEAM: TEAM,
  ACCESS_AUD: AUD,
  ACCESS_EMAIL: "User@example.com",
  ACCESS_MAC_ID: "tesla-mac",
};
const HEADER = { alg: "RS256", kid: "k1" };

let privateKey: CryptoKey;
let otherKey: CryptoKey;
let publicJwk: JsonWebKey;

function b64url(bytes: Uint8Array): string {
  return btoa(String.fromCharCode(...bytes)).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function enc(obj: unknown): string {
  return b64url(new TextEncoder().encode(JSON.stringify(obj)));
}

async function generateKey(): Promise<CryptoKeyPair> {
  return crypto.subtle.generateKey(
    {
      name: "RSASSA-PKCS1-v1_5",
      modulusLength: 2048,
      publicExponent: new Uint8Array([1, 0, 1]),
      hash: "SHA-256",
    },
    true,
    ["sign", "verify"],
  );
}

async function signToken(header: object, payload: object, key: CryptoKey = privateKey): Promise<string> {
  const data = `${enc(header)}.${enc(payload)}`;
  const sig = new Uint8Array(
    await crypto.subtle.sign("RSASSA-PKCS1-v1_5", key, new TextEncoder().encode(data)),
  );
  return `${data}.${b64url(sig)}`;
}

/** 기본 주장. 시각 now 기준으로 한 시간 뒤까지 유효하다. */
function claims(extra: Record<string, unknown> = {}, now = NOW): Record<string, unknown> {
  return {
    iss: ISS,
    aud: AUD,
    iat: Math.floor(now / 1000),
    exp: Math.floor(now / 1000) + 3600,
    email: "user@example.com",
    ...extra,
  };
}

function requestWith(token: string | null, url = "https://tdc.example/api/records"): Request {
  const headers = new Headers();
  if (token !== null) headers.set("Cf-Access-Jwt-Assertion", token);
  return new Request(url, { headers });
}

const certsOk = () => Response.json({ keys: [publicJwk] });

let certsFetch: ReturnType<typeof vi.fn>;

beforeAll(async () => {
  const pair = await generateKey();
  privateKey = pair.privateKey;
  otherKey = (await generateKey()).privateKey;
  publicJwk = {
    ...(await crypto.subtle.exportKey("jwk", pair.publicKey)),
    kid: "k1",
    alg: "RS256",
    use: "sig",
  } as JsonWebKey;
});

beforeEach(() => {
  clearKeyCache();
  certsFetch = vi.fn(async () => certsOk());
  vi.stubGlobal("fetch", certsFetch);
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("팀 로그인 토큰 검증", () => {
  it("test_auth_valid_email_token_is_person", async () => {
    const token = await signToken(HEADER, claims());
    expect(await identify(requestWith(token), ACCESS, NOW)).toBe("person");
  });

  it("test_auth_service_token_without_email_is_mac", async () => {
    const token = await signToken(HEADER, claims({ email: undefined, common_name: "tesla-mac" }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBe("mac");
  });

  it("test_auth_other_email_or_other_token_is_null", async () => {
    const person = await signToken(HEADER, claims({ email: "other@example.com" }));
    expect(await identify(requestWith(person), ACCESS, NOW)).toBeNull();
    const mac = await signToken(HEADER, claims({ email: undefined, common_name: "other-token" }));
    expect(await identify(requestWith(mac), ACCESS, NOW)).toBeNull();
    const both = await signToken(HEADER, claims({ email: "other@example.com", common_name: "tesla-mac" }));
    expect(await identify(requestWith(both), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_any_missing_setting_is_null", async () => {
    const token = await signToken(HEADER, claims());
    for (const key of Object.keys(ACCESS) as (keyof AuthEnv)[]) {
      expect(await identify(requestWith(token), { ...ACCESS, [key]: undefined }, NOW)).toBeNull();
      const local = new Request("http://localhost:8787/");
      expect(await identify(local, { [key]: ACCESS[key], LOCAL: "1" }, NOW)).toBeNull();
    }
  });

  it("test_auth_no_email_and_no_common_name_is_null", async () => {
    const token = await signToken(HEADER, claims({ email: undefined }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_wrong_signature_is_null", async () => {
    const token = await signToken(HEADER, claims(), otherKey);
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_alg_none_is_null", async () => {
    const token = `${enc({ alg: "none", kid: "k1" })}.${enc(claims())}.`;
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_alg_hs256_is_null", async () => {
    const token = await signToken({ alg: "HS256", kid: "k1" }, claims());
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_wrong_aud_is_null", async () => {
    const token = await signToken(HEADER, claims({ aud: "other-aud" }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_aud_array_containing_value_is_accepted", async () => {
    const token = await signToken(HEADER, claims({ aud: ["other-aud", AUD] }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBe("person");
  });

  it("test_auth_expired_token_is_null", async () => {
    const token = await signToken(HEADER, claims({ exp: Math.floor(NOW / 1000) - 1 }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_wrong_iss_is_null", async () => {
    const token = await signToken(HEADER, claims({ iss: "https://evil.cloudflareaccess.com" }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_nbf_within_skew_is_accepted", async () => {
    const token = await signToken(HEADER, claims({ nbf: Math.floor(NOW / 1000) + 30 }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBe("person");
  });

  it("test_auth_nbf_beyond_skew_is_null", async () => {
    const token = await signToken(HEADER, claims({ nbf: Math.floor(NOW / 1000) + 120 }));
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_missing_header_is_null", async () => {
    expect(await identify(requestWith(null), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_malformed_token_is_null", async () => {
    expect(await identify(requestWith("not-a-jwt"), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_certs_fetch_failure_is_null", async () => {
    certsFetch.mockImplementation(async () => new Response("err", { status: 500 }));
    const token = await signToken(HEADER, claims());
    expect(await identify(requestWith(token), ACCESS, NOW)).toBeNull();
  });

  it("test_auth_team_with_dot_is_null_without_fetch", async () => {
    const token = await signToken(HEADER, claims());
    expect(await identify(requestWith(token), { ...ACCESS, ACCESS_TEAM: "my.team" }, NOW)).toBeNull();
    expect(certsFetch).not.toHaveBeenCalled();
  });
});

describe("설정 조합", () => {
  it("test_auth_only_team_configured_is_null", async () => {
    const token = await signToken(HEADER, claims());
    expect(await identify(requestWith(token), { ACCESS_TEAM: TEAM }, NOW)).toBeNull();
  });

  it("test_auth_only_aud_configured_is_null", async () => {
    const token = await signToken(HEADER, claims());
    expect(await identify(requestWith(token), { ACCESS_AUD: AUD }, NOW)).toBeNull();
  });

  it("test_auth_half_config_with_local_flag_is_null", async () => {
    expect(
      await identify(new Request("http://localhost:8787/api/records"), { ACCESS_TEAM: TEAM, LOCAL: "1" }, NOW),
    ).toBeNull();
  });

  it("test_auth_no_config_is_null", async () => {
    expect(await identify(new Request("http://localhost:8787/api/records"), {}, NOW)).toBeNull();
  });
});

describe("로컬 모드", () => {
  it("test_auth_local_localhost_defaults_to_person", async () => {
    expect(await identify(new Request("http://localhost:8787/"), { LOCAL: "1" }, NOW)).toBe("person");
  });

  it("test_auth_local_127_with_mac_header_is_mac", async () => {
    const req = new Request("http://127.0.0.1:8787/api/morning", { headers: { "x-local-role": "mac" } });
    expect(await identify(req, { LOCAL: "1" }, NOW)).toBe("mac");
  });

  it("test_auth_local_outside_host_is_null_even_with_mac_header", async () => {
    const req = new Request("https://tdc.example/api/morning", { headers: { "x-local-role": "mac" } });
    expect(await identify(req, { LOCAL: "1" }, NOW)).toBeNull();
  });

  it("test_auth_local_flag_other_than_one_is_null", async () => {
    expect(await identify(new Request("http://localhost:8787/"), { LOCAL: "0" }, NOW)).toBeNull();
  });
});

describe("공개 키 캐시", () => {
  it("test_auth_key_fetched_once_for_repeated_valid_tokens", async () => {
    const token = await signToken(HEADER, claims());
    await identify(requestWith(token), ACCESS, NOW);
    await identify(requestWith(token), ACCESS, NOW + 1000);
    expect(certsFetch).toHaveBeenCalledTimes(1);
  });

  it("test_auth_unknown_kid_refetch_at_most_once_per_minute", async () => {
    const valid = await signToken(HEADER, claims());
    await identify(requestWith(valid), ACCESS, NOW);
    expect(certsFetch).toHaveBeenCalledTimes(1);

    const unknown = await signToken({ alg: "RS256", kid: "k2" }, claims());
    expect(await identify(requestWith(unknown), ACCESS, NOW + 61_000)).toBeNull();
    expect(certsFetch).toHaveBeenCalledTimes(2);

    expect(await identify(requestWith(unknown), ACCESS, NOW + 90_000)).toBeNull();
    expect(certsFetch).toHaveBeenCalledTimes(2);

    expect(await identify(requestWith(unknown), ACCESS, NOW + 122_000)).toBeNull();
    expect(certsFetch).toHaveBeenCalledTimes(3);
  });

  it("test_auth_keys_refetched_after_one_hour", async () => {
    const token = await signToken(HEADER, claims({}, NOW + 3_600_001));
    await identify(requestWith(token), ACCESS, NOW);
    await identify(requestWith(token), ACCESS, NOW + 3_600_001);
    expect(certsFetch).toHaveBeenCalledTimes(2);
  });
});
