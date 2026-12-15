# Operations guide — Juice Shop lab

Product version v0.2.0. Local laboratory and public test data only. Integrated DAST, GitHub App, individual RBAC, billing and real peer benchmarks are not shipped. The adapter does not attest scanner execution, coverage, applicability or exploitability.

## Setup (Windows PowerShell)

Prerequisites: Python 3.11+, running Docker Desktop, Git. Extract the platform archive and this kit separately. In `appsec-platform`:

```powershell
python -m app.setup_local
python -m app.setup_local --serve
```

Open http://127.0.0.1:8080, user `demo`, generated password stored in `.env`. Never share credentials. Create an `OWASP Juice Shop` project with CRITICAL threshold and import `examples/block.json` for a synthetic demonstration.

In a second terminal:

```powershell
docker pull bkimminich/juice-shop
docker run -d --name juice-shop -p 127.0.0.1:3000:3000 bkimminich/juice-shop
docker ps
```

Open http://127.0.0.1:3000. Never expose the lab to the internet.

## Real public-source SCA

Run from this kit's root directory. Do not install repository dependencies or run its source. Default image tags are used only for this local lab; record digests and use reviewed pinned versions for production.

```powershell
git clone --depth 1 https://github.com/juice-shop/juice-shop.git
$src = (Resolve-Path .\juice-shop).Path
$revision = git -C $src rev-parse HEAD
New-Item -ItemType Directory -Force .\reports | Out-Null
$out = (Resolve-Path .\reports).Path
docker run --rm --mount "type=bind,source=$src,target=/src,readonly" --mount "type=bind,source=$out,target=/out" aquasec/trivy fs --scanners vuln --format json --output /out/juice-shop-sca.json /src
if ($LASTEXITCODE -ne 0) { throw 'Trivy failed; do not import the result' }
python .\make_sca_bundle.py .\reports\juice-shop-sca.json .\reports\juice-shop-bundle.json --revision $revision
```

Import `reports/juice-shop-bundle.json` in the platform with the correct project selected. The revision represents cloned source, not necessarily the running image. Only SCA is declared; do not claim SAST, IaC or Secrets completion. A BLOCK due to missing coverage is expected. If the adapter rejects the size, do not truncate the report: large-report ingestion remains a product limitation. The vulnerability database may change over time.

## Review checklist

Check login, project creation, search, filters, pagination, audit, finding fields, policy explanation, onboarding and error states. Distinguish synthetic fixtures from externally produced dependency evidence. Do not claim exploitability, DAST coverage or merge authorization.

Stop with Ctrl+C in the platform terminal; run `docker stop juice-shop` and `docker rm juice-shop`. Preserve test reports; do not publish `.env`.

## Future role-based documentation

Customer Admin: connect providers, invite users, policies, billing and audit. AppSec: triage, evidence, SLAs and exceptions within granted authority. Developer: assigned findings, recommendations, tickets and retest requests. SaaS Owner: commercial operations and service health without implicit access to customer source code. Document prerequisites, permissions, steps, results, errors and rollback in both languages.

References: https://github.com/juice-shop/juice-shop ; https://github.com/aquasecurity/trivy
