import { readFileSync } from "node:fs";
import { join } from "node:path";
import { expect, it } from "vitest";
import { launchVerificationServer, runControlOmb } from "../scripts/control-omb.ts";

it("keeps a native routine's workspace available without enabling its desktop", async () => {
  const fixture = await launchVerificationServer(process.env);
  const api = async (method: string, path: string, body?: unknown) => {
    const response = await fetch(`${fixture.info.url}${path}`, { method,
      headers: { "content-type": "application/json", origin: fixture.info.url },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const value = await response.json() as any;
    expect(response.ok, JSON.stringify(value)).toBe(true);
    return value;
  };
  try {
    const { bot } = await runControlOmb(["new-bot", "--name", "Workspace fixture", "--url", fixture.info.url]) as any;
    await api("PATCH", `/api/bots/${bot.id}`, { computer: null, browser: false });
    const { routine } = await api("POST", "/api/routines", { botId: bot.id, name: "Workspace check", prompt: "Inspect your local workspace only.",
      schedule: { type: "cron", expression: "0 9 * * *", timeZone: "Asia/Baghdad" }, runOn: "maus", enabled: false });
    const { run } = await api("POST", `/api/routines/${routine.id}/run`);
    await expect.poll(async () => (await api("GET", "/api/routines")).runs.find((item: any) => item.id === run.id)?.status,
      { timeout: 20_000 }).toBe("completed");
    const dump = JSON.parse(readFileSync(join(fixture.info.dataDir, "fake-claude-dump.json"), "utf8"));
    expect(dump.systemPrompt).toContain("Your native shell and file tools can work in your configured workspace without mounting a desktop.");
    expect(dump.systemPrompt).not.toContain("To use files on this computer, switch");
    const after = (await api("GET", "/api/bots?messages=0")).bots.find((item: any) => item.id === bot.id);
    expect(after.computer).toBeUndefined();
    expect(after.browser).toBe(false);
  } finally { await fixture.close(); }
}, 90_000);
