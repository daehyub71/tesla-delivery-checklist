-- 기록 한 줄씩(키 = 이름:대상). at 은 누른 시각(밀리초).
CREATE TABLE IF NOT EXISTS entries (
  key TEXT PRIMARY KEY,
  value TEXT,
  at INTEGER NOT NULL
);

-- 맥이 올린 아침 작업 결과. 한 줄만 둔다.
CREATE TABLE IF NOT EXISTS morning (
  id INTEGER PRIMARY KEY CHECK (id = 1),
  body TEXT NOT NULL,
  ran_at TEXT NOT NULL
);
