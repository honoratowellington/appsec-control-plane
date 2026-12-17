/**
 * GitHub Actions workflow the customer copies into the repository (ADR-0021).
 * The scanners run in the customer's CI; only SARIF reaches the platform. Images are pinned by
 * version; docs/integracao/ANALISE-DE-CODIGO.md recommends pinning by digest too.
 * Keep in sync with docs/integracao/github-actions.yml.
 *
 * On pull requests the same scanners run and each report goes to the merge gate (ADR-0022):
 * the job fails when a policy rule in "enforce" mode selects a finding, so making the `scan`
 * check required in the branch protection blocks the merge. Rules in "monitor" only report.
 */
export const SCANNER_VERSIONS = { semgrep: "1.189.0", gitleaks: "v8.30.1", trivy: "0.77.0" } as const;

export function githubWorkflow(ingestUrl: string, branch: string): string {
  const b = /^[A-Za-z0-9._/-]{1,200}$/.test(branch) ? branch : "main";
  const gateUrl = ingestUrl.replace(/\/sarif$/, "/gate");
  return `name: AppSec Control Plane
on:
  push:
    branches: [${b}]
  pull_request:
    branches: [${b}]
  schedule:
    - cron: "17 6 * * 1"
  workflow_dispatch:
permissions:
  contents: read
jobs:
  scan:
    runs-on: ubuntu-latest
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - name: Semgrep (SAST)
        run: >-
          docker run --rm -v "$PWD:/src" -w /src semgrep/semgrep:${SCANNER_VERSIONS.semgrep}
          semgrep scan --config p/default --metrics off --sarif --output semgrep.sarif
      - name: Gitleaks (segredos)
        run: >-
          docker run --rm -v "$PWD:/src" ghcr.io/gitleaks/gitleaks:${SCANNER_VERSIONS.gitleaks}
          dir /src --redact --exit-code 0 --report-format sarif --report-path /src/gitleaks.sarif
      - name: Trivy (dependências e IaC)
        run: >-
          docker run --rm -v "$PWD:/src" aquasec/trivy:${SCANNER_VERSIONS.trivy}
          fs --scanners vuln,misconfig --format sarif --output /src/trivy.sarif /src
      - name: Enviar resultados (SARIF)
        if: github.event_name != 'pull_request'
        env:
          ACP_TOKEN: \${{ secrets.ACP_INGEST_TOKEN }}
        run: |
          for f in semgrep.sarif gitleaks.sarif trivy.sarif; do
            curl -sS --fail-with-body --retry 3 -X POST \\
              "${ingestUrl}?commit=$GITHUB_SHA&ref=$GITHUB_REF_NAME" \\
              -H "Authorization: Bearer $ACP_TOKEN" \\
              -H "Content-Type: application/sarif+json" \\
              --data-binary "@$f"
          done
      - name: Verificar políticas (pull request)
        if: github.event_name == 'pull_request'
        env:
          ACP_TOKEN: \${{ secrets.ACP_INGEST_TOKEN }}
          TARGET: \${{ github.base_ref }}
          HEAD_SHA: \${{ github.event.pull_request.head.sha }}
        run: |
          status=0
          for f in semgrep.sarif gitleaks.sarif trivy.sarif; do
            curl -sS --fail-with-body --retry 3 -X POST "${gateUrl}" \\
              --url-query "branch=$TARGET" --url-query "commit=$HEAD_SHA" \\
              -H "Authorization: Bearer $ACP_TOKEN" \\
              -H "Content-Type: application/sarif+json" \\
              --data-binary "@$f" -o gate.json
            jq -r .summary gate.json
            if [ "$(jq -r .decision gate.json)" = "block" ]; then status=1; fi
          done
          exit $status
`;
}
