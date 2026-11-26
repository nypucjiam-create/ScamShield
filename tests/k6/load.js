// k6 load test: message scans through the Business API (X-API-Key), 10 virtual users.
// Each key is limited to 60 requests/minute, so every VU paces itself to ~1 request per 10 s.
// Use a key from a TEST organization only:
//   docker run --rm -i -e BASE_URL=http://host.docker.internal:8000 -e API_KEY=ssk_... grafana/k6:0.57.0 run - < tests/k6/load.js
// Indicative target from the plan: p95 < 800 ms for a message scan at 10 VUs (network checks off or cached).
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE_URL || "http://127.0.0.1:8000";
const KEY = __ENV.API_KEY;

export const options = {
  scenarios: { scans: { executor: "constant-vus", vus: 10, duration: __ENV.DURATION || "1m" } },
  thresholds: {
    http_req_failed: ["rate<0.01"],
    // Text-only messages: local rules + ML only.
    "http_req_duration{links:no}": ["p(95)<800"],
    // Messages with links also run live DNS/TLS/RDAP lookups on each URL (bounded by 5 s timeouts).
    "http_req_duration{links:yes}": ["p(95)<5000"],
  },
};

const MESSAGES = [
  "Срочно! Ваша карта заблокирована. Продиктуйте код из SMS оператору, чтобы разблокировать.", // SYNTHETIC
  "Сіз ұтыс ұттыңыз! Сыйлықты алу үшін жеткізу ақысын төлеңіз: bit.ly/prize-kz", // SYNTHETIC
  "Hi, your parcel is waiting. Pay the 490 KZT customs fee here to release it.", // SYNTHETIC
  "Добрый день, встреча переносится на 15:00, кабинет 204.", // SYNTHETIC benign
];

export function setup() {
  if (!KEY) throw new Error("Set API_KEY to a test organization's API key (ssk_...)");
}

export default function () {
  const text = MESSAGES[Math.floor(Math.random() * MESSAGES.length)];
  const r = http.post(`${BASE}/api/v1/scans/message`, JSON.stringify({ text, locale: "ru" }), {
    headers: { "Content-Type": "application/json", "X-API-Key": KEY },
    tags: { kind: "scan", links: /https?:|\w+\.\w{2,}\//.test(text) ? "yes" : "no" },
  });
  check(r, { "scan 200": (x) => x.status === 200, "has score": (x) => typeof x.json("result.risk_score") === "number" });
  sleep(10);
}
