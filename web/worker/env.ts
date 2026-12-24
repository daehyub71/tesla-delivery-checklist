/**
 * Worker 가 쓰는 바인딩의 최소 모양. @cloudflare/workers-types 를 들이지 않으려고
 * 실제로 쓰는 메서드만 직접 정의한다.
 */

export interface D1PreparedStatement {
  bind(...values: unknown[]): D1PreparedStatement;
  all<T = Record<string, unknown>>(): Promise<{ results: T[] }>;
  first<T = Record<string, unknown>>(): Promise<T | null>;
  run(): Promise<unknown>;
}

/** batch 는 한 트랜잭션으로 실행된다. */
export interface D1Database {
  prepare(query: string): D1PreparedStatement;
  batch(statements: D1PreparedStatement[]): Promise<unknown[]>;
}

export interface Fetcher {
  fetch(request: Request): Promise<Response>;
}

export interface Env {
  /** 팀 이름(예: "myteam" → https://myteam.cloudflareaccess.com). 비밀로 넣는다. */
  ACCESS_TEAM?: string;
  /** Access 애플리케이션의 AUD 태그. 비밀로 넣는다. */
  ACCESS_AUD?: string;
  /** 들어올 수 있는 사람의 메일 주소 하나. 비밀로 넣는다. */
  ACCESS_EMAIL?: string;
  /** 맥이 쓰는 서비스 토큰의 Client ID. 비밀로 넣는다. */
  ACCESS_MAC_ID?: string;
  /** "1" 이면 로컬 개발 모드(127.0.0.1 · localhost 에서만 로그인 없이 연다). */
  LOCAL?: string;
  DB: D1Database;
  ASSETS: Fetcher;
}
