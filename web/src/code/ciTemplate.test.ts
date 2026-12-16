import { describe, expect, it } from "vitest";
import doc from "../../../docs/integracao/github-actions.yml?raw";
import { githubWorkflow } from "./ciTemplate";

describe("CI workflow template", () => {
  it("matches the copy in docs/integracao (keep both in sync)", () => {
    expect(githubWorkflow("https://SEU_DOMINIO/api/v1/ingest/sarif", "main")).toBe(doc);
  });

  it("never embeds a token and falls back to main for odd branch names", () => {
    const yaml = githubWorkflow("https://x/api/v1/ingest/sarif", "main; rm -rf /");
    expect(yaml).toContain("branches: [main]");
    expect(yaml).toContain("${{ secrets.ACP_INGEST_TOKEN }}");
    expect(yaml).not.toMatch(/acp_ing_[A-Za-z0-9]/);
    expect(yaml).toContain("persist-credentials: false");
  });
});
