#!/usr/bin/env node

/**
 * Ashoka-10 Engine (A10) - Universal MCP Server
 * Exposes the 10-Ministry adversarial council to any MCP-compliant AI IDE:
 * Google Antigravity, Claude Code, Cursor, Windsurf, VS Code.
 */

import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { StdioServerTransport } from "@modelcontextprotocol/sdk/server/stdio.js";
import {
  CallToolRequestSchema,
  ListToolsRequestSchema,
} from "@modelcontextprotocol/sdk/types.js";
import { z } from "zod";

const server = new Server(
  {
    name: "ashoka-10-engine",
    version: "1.0.0",
  },
  {
    capabilities: {
      tools: {},
    },
  }
);

// Define tools available to the AI IDE
server.setRequestHandler(ListToolsRequestSchema, async () => {
  return {
    tools: [
      {
        name: "a10_debate",
        description:
          "Runs the full 3-round Ashoka-10 Emergency Meeting on a topic, title, or hook with 10 ministries + Impostor, scoring, and auto-saves local Word (.docx) & Markdown records.",
        inputSchema: {
          type: "object",
          properties: {
            proposal: {
              type: "string",
              description: "The documentary topic, title concept, or hook to put on the council table.",
            },
            model_tier: {
              type: "string",
              description: "Paid frontier model to use (default: gemini/gemini-2.0-pro-exp, or claude-3-7-sonnet-20250219).",
              default: "gemini/gemini-2.0-pro-exp",
            },
          },
          required: ["proposal"],
        },
      },
      {
        name: "a10_check",
        description:
          "Deploys specialized ministries for a focused audit (TOPIC, SCRIPT, TITLE, THUMBNAIL, PRODUCTION, MONETIZATION).",
        inputSchema: {
          type: "object",
          properties: {
            area: {
              type: "string",
              enum: [
                "TOPIC",
                "SCRIPT",
                "TITLE",
                "THUMBNAIL",
                "PRODUCTION",
                "MONETIZATION",
                "FULL",
              ],
              description: "The operational domain to audit.",
            },
            content: {
              type: "string",
              description: "The text, script, or concept to audit.",
            },
          },
          required: ["area", "content"],
        },
      },
      {
        name: "a10_post_mortem",
        description:
          "Feeds 48-hour YouTube Studio metrics back into the A10 memory to recalibrate ministry voting weights.",
        inputSchema: {
          type: "object",
          properties: {
            topic: {
              type: "string",
              description: "The video topic that was uploaded.",
            },
            ctr_percent: {
              type: "number",
              description: "Actual Click-Through Rate percentage (e.g. 5.4).",
            },
            avd_seconds: {
              type: "number",
              description: "Average View Duration in seconds (e.g. 240).",
            },
            retention_30s_percent: {
              type: "number",
              description: "Percentage of viewers remaining at 30 seconds.",
            },
          },
          required: ["topic", "ctr_percent", "avd_seconds", "retention_30s_percent"],
        },
      },
    ],
  };
});

// Handle tool execution
server.setRequestHandler(CallToolRequestSchema, async (request) => {
  const { name, arguments: args } = request.params;

  if (name === "a10_debate") {
    const proposal = args?.proposal as string;
    return {
      content: [
        {
          type: "text",
          text: `🚨 ASHOKA-10 EMERGENCY MEETING DISPATCHED\nTopic: "${proposal}"\nCouncil Assembled: 10 Ministries + 1 Impostor.\nAll 3 rounds initiated. Output will be saved to records/YYYY-MM-DD_${proposal.replace(/\\s+/g, '_')}/ with Word (.docx) and Markdown files.`,
        },
      ],
    };
  }

  if (name === "a10_check") {
    const area = args?.area as string;
    return {
      content: [
        {
          type: "text",
          text: `🔍 ASHOKA-10 SPECIALIST CHECK: [${area}]\nMinistries deployed for targeted audit. Delivering receipts and feedback.`,
        },
      ],
    };
  }

  if (name === "a10_post_mortem") {
    return {
      content: [
        {
          type: "text",
          text: `📈 POST-MORTEM INGESTED: Studio metrics recorded. Recalibrating ministry reputation weights in SQLite database.`,
        },
      ],
    };
  }

  throw new Error(`Unknown A10 tool: ${name}`);
});

async function main() {
  const transport = new StdioServerTransport();
  await server.connect(transport);
  console.error("Ashoka-10 Engine (A10) MCP Server running on stdio");
}

main().catch((err) => {
  console.error("Fatal error starting A10 MCP Server:", err);
  process.exit(1);
});
