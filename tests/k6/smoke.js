// k6 smoke test: a handful of requests to prove the stack answers and core endpoints work.
//   docker run --rm -i -e BASE_URL=http://host.docker.internal:8000 grafana/k6:0.57.0 run - < tests/k6/smoke.js
import http from "k6/http";
import { check, sleep } from "k6";

const BASE = __ENV.BASE_URL || "http://127.0.0.1:8000";
const API = `${BASE}/api/v1`;

export const options = {
  vus: 1,
  iterations: 5,
  thresholds: { checks: ["rate==1"], http_req_failed: ["rate<0.01"], http_req_duration: ["p(95)<800"] },
};

export default function () {
  check(http.get(`${API}/health/live`), { "live 200": (r) => r.status === 200 });
  check(http.get(`${API}/health/ready`), { "ready 200": (r) => r.status === 200 });
  check(http.get(`${API}/billing/plans`), {
    "plans 200": (r) => r.status === 200,
    "three plans": (r) => (r.json() || []).length >= 3,
  });
  check(http.get(`${API}/public/brands`), { "brands 200": (r) => r.status === 200 });
  sleep(0.5);
}
