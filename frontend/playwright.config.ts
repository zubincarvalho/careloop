import { defineConfig } from "@playwright/test";
import path from "node:path";

// The e2e run gets its own ports and SQLite file so it never touches the dev database.
const API_PORT = process.env.E2E_API_PORT ?? "8100";
const WEB_PORT = process.env.E2E_WEB_PORT ?? "3100";
const API = `http://localhost:${API_PORT}`;
const WEB = `http://localhost:${WEB_PORT}`;
const DB = path.resolve(__dirname, "../backend/e2e.db");

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  timeout: 120_000,
  expect: { timeout: 10_000 },
  reporter: [["list"], ["html", { open: "never" }]],
  use: { baseURL: WEB, trace: "retain-on-failure" },
  webServer: [
    {
      command: `uv run uvicorn app.main:app --port ${API_PORT}`,
      cwd: path.resolve(__dirname, "../backend"),
      env: { LLM_MODE: "mock", SOAP_MODE: "mock", AGENT_REPLAY_DELAY: "0.25", DATABASE_URL: `sqlite:///${DB}`, FRONTEND_URL: WEB },
      url: `${API}/health`,
      reuseExistingServer: false,
      timeout: 60_000,
    },
    {
      command: `npm run dev -- --port ${WEB_PORT}`,
      env: { NEXT_PUBLIC_API_URL: API },
      url: WEB,
      reuseExistingServer: false,
      timeout: 120_000,
    },
  ],
});

export { API };
