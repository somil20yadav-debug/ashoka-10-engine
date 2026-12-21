#!/usr/bin/env node
/**
 * Ashoka-10 Engine (A10) - MCP Server
 * Every tool call runs the REAL Python engine via `python -m core.cli mcp-call`
 * and returns its JSON. No acknowledgement-only replies.
 * Env: A10_PYTHON (default "python3"), A10_REPO (default: cwd).
 */
import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import { CallToolRequestSchema, ListToolsRequestSchema } from "@modelcontextprotocol/sdk/types.js";
import { execFile } from "node:child_process";

const PYTHON = process.env.A10_PYTHON || "python3";
const REPO = process.env.A10_REPO || process.cwd();

function runEngine(tool: string, args: unknown): Promise<string> {
  return new Promise((resolve) => {
    execFile(
      PYTHON,
      ["-m", "core.cli", "mcp-call", tool, JSON.stringify(args ?? {})],
      { cwd: REPO, timeout: 600_000, maxBuffer: 16 * 1024 * 1024 },
      (err, stdout, stderr) => {
        const lines = (stdout || "").trim().split("\n");
        const jsonLine = [...lines].reverse().find((l) => l.trim().startsWith("{"));
        if (jsonLine) return resolve(jsonLine);
        resolve(JSON.stringify({ tool, error: `engine failed: ${err?.message || stderr || "no output"}` }));
      }
    );
  });
}

const server = new Server(
  { name: "ashoka-10-engine", version: "1.1.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler(ListToolsRequestSchema, async () => ({
  tools: [
    {
      name: "a10_debate",
      description: "Run the real 11-ministry council debate; returns verdict, score, dossier path and production pack.",
      inputSchema: {
        type: "object",
        properties: {
          proposal: { type: "string" },
          niche: { type: "string", enum: ["history", "stickman", "finance", "tech", "general"] },
          format: { type: "string", enum: ["long", "shorts"] },
          mode: { type: "string", enum: ["full", "5_ministry", "single_prompt"] },
          offline: { type: "boolean" },
        },
        required: ["proposal"],
      },
    },
    {
      name: "a10_check",
      description: "Targeted ministry audit of topic/script/title/thumbnail/production/monetization.",
      inputSchema: {
        type: "object",
        properties: {
          area: { type: "string", enum: ["TOPIC", "SCRIPT", "TITLE", "THUMBNAIL", "PRODUCTION", "MONETIZATION", "FULL"] },
          content: { type: "string" },
          offline: { type: "boolean" },
        },
        required: ["area", "content"],
      },
    },
    {
      name: "a10_pack",
      description: "Build production pack: versioned scenes, style lock, two-image motion prompts, titles, series.",
      inputSchema: {
        type: "object",
        properties: {
          topic: { type: "string" },
          format: { type: "string", enum: ["long", "shorts"] },
          niche: { type: "string" },
          reference_image: { type: "string" },
          style: { type: "string" },
          character_sheet: { type: "string" },
        },
        required: ["topic"],
      },
    },
    {
      name: "a10_post_mortem",
      description: "Record real video results into the learning loop (views, CTR, AVD, retention).",
      inputSchema: {
        type: "object",
        properties: {
          topic: { type: "string" },
          views: { type: "number" },
          ctr_percent: { type: "number" },
          avd_seconds: { type: "number" },
          retention_30s_percent: { type: "number" },
        },
        required: ["topic", "views"],
      },
    },
  ],
}));

server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;
  const text = await runEngine(name, args);
  return { content: [{ type: "text", text }] };
});

async function main() {
  await server.connect(new StdioServerTransport());
  console.error("Ashoka-10 Engine (A10) MCP Server running on stdio (real engine bridge)");
}
main().catch((err) => { console.error("Fatal error starting A10 MCP Server:", err); process.exit(1); });
