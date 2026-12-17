"""A demonstration organization with 13 weeks of fictitious history (presentations).

`python -m acp.cli demo create --admin-email <e-mail>` builds a complete organization in one
transaction, with the migrator credentials: members, systems with owners, inventory, two
repositories connected to code analysis, weekly scans from Semgrep, Gitleaks and Trivy, findings
that are opened, fixed, reopened and triaged over time, a policy that started in monitor mode and
now blocks, pull request checks and the audit trail of all that. Every screen (overview, metrics,
findings, code analysis, policies, audit) then shows something meaningful.

Everything is fictitious: names, people (e-mails under `.example`, they cannot sign in), code
paths and commits. Package vulnerabilities use real public CVE identifiers so the screens look
like a real report. The organization is flagged `demo`: the web shows a banner and the operator
can delete it without an ended contract (`org delete`, or `demo create --replace`).
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import Connection, text

from acp import org_purge

DEFAULT_NAME = "Demonstração · Loja Exemplo"
ISSUER = org_purge.DEMO_ISSUER
WEEKS = 14  # scans at weeks 0..13; week 13 is about two hours ago
DESCRIPTION = "Dado de demonstração, fictício."


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    email: str
    role: str


PEOPLE = [
    Person("carla", "Carla Mendes", "carla.mendes@loja-exemplo.example", "appsec"),
    Person("diego", "Diego Rocha", "diego.rocha@loja-exemplo.example", "developer"),
    Person("paula", "Paula Lima", "paula.lima@loja-exemplo.example", "auditor"),
]

# name, criticality, data classification, business owner, technical owner
SYSTEMS = [
    ("Loja online", "critical", "confidential", "admin", "carla"),
    ("App de pagamentos", "high", "restricted", "admin", "diego"),
    ("Portal do cliente", "medium", "internal", "admin", "carla"),
    ("Site institucional", "low", "public", None, None),
    ("Ferramenta interna", "unclassified", "unclassified", None, None),
]
# key, kind, name, external id, systems (index into SYSTEMS)
ASSETS = [
    ("loja", "repository", "loja-web", "github:loja-exemplo/loja-web", [0]),
    ("pag", "repository", "pagamentos-api", "github:loja-exemplo/pagamentos-api", [1]),
    ("api", "api", "API de pedidos", "https://api.loja-exemplo.example/pedidos", [0, 2]),
    (
        "portal",
        "application",
        "Portal do cliente (web)",
        "https://portal.loja-exemplo.example",
        [2],
    ),
    ("site", "repository", "site-institucional", "github:loja-exemplo/site", [3]),
    ("worker", "workload", "worker-relatorios", "k8s:prod/worker-relatorios", []),
]
TOOLS = {
    "semgrep": ("1.95.0", ["sast"]),
    "gitleaks": ("8.21.2", ["secrets"]),
    "trivy": ("0.57.1", ["sca", "iac"]),
}


@dataclass(frozen=True)
class F:
    """One fictitious finding and its life: detected, fixed, reopened, triaged (in weeks)."""

    repo: str
    tool: str
    category: str
    rule: str
    title: str
    severity: str
    path: str
    line: int | None
    detected: int
    fixed: int | None = None
    reopened: int | None = None
    triage: tuple[str, str, int] | None = None  # status, reason, week
    cwe: tuple[str, ...] = ()
    cve: str | None = None
    package: str | None = None
    installed: str | None = None
    fixed_version: str | None = None

    @property
    def fingerprint(self) -> str:
        key = f"demo:{self.repo}:{self.tool}:{self.rule}:{self.path}:{self.line}"
        return hashlib.sha256(key.encode()).hexdigest()

    def present(self, week: int) -> bool:
        if week < self.detected:
            return False
        if self.fixed is not None and self.fixed <= week:
            return self.reopened is not None and self.reopened <= week
        return True


SEMGREP = "https://semgrep.dev/r/"
AVD = "https://avd.aquasec.com/nvd/"
FINDINGS = [
    # loja-web: SAST
    F(
        "loja",
        "semgrep",
        "sast",
        "javascript.express.security.audit.xss.direct-response-write",
        "Dado do usuário escrito direto na resposta (XSS)",
        "medium",
        "src/routes/busca.js",
        42,
        0,
        fixed=3,
        cwe=("CWE-79",),
    ),
    F(
        "loja",
        "semgrep",
        "sast",
        "javascript.sequelize.security.audit.sequelize-injection-express",
        "Consulta SQL montada com entrada do usuário",
        "high",
        "src/repos/pedidos.js",
        88,
        0,
        fixed=2,
        cwe=("CWE-89",),
    ),
    F(
        "loja",
        "semgrep",
        "sast",
        "javascript.express.security.audit.express-open-redirect",
        "Redirecionamento para URL vinda do usuário",
        "medium",
        "src/routes/login.js",
        23,
        2,
        fixed=6,
        cwe=("CWE-601",),
    ),
    F(
        "loja",
        "semgrep",
        "sast",
        "javascript.express.security.audit.express-path-join-resolve-traversal",
        "Caminho de arquivo montado com entrada do usuário",
        "high",
        "src/routes/arquivos.js",
        15,
        6,
        cwe=("CWE-22",),
    ),
    F(
        "loja",
        "semgrep",
        "sast",
        "javascript.jsonwebtoken.security.jwt-none-alg",
        "Token JWT aceito sem algoritmo de assinatura",
        "high",
        "src/auth/token.js",
        19,
        5,
        fixed=6,
        cwe=("CWE-347",),
    ),
    F(
        "loja",
        "semgrep",
        "sast",
        "javascript.react.security.audit.react-dangerouslysetinnerhtml",
        "HTML do comentário renderizado sem sanitizar",
        "medium",
        "src/components/Comentario.jsx",
        33,
        7,
        fixed=10,
        cwe=("CWE-79",),
    ),
    F(
        "loja",
        "semgrep",
        "sast",
        "javascript.express.security.audit.express-cookie-session-no-secure",
        "Cookie de sessão sem o atributo Secure",
        "medium",
        "src/app.js",
        61,
        9,
        cwe=("CWE-614",),
    ),
    # pagamentos-api: SAST
    F(
        "pag",
        "semgrep",
        "sast",
        "python.django.security.injection.sql.sql-injection-using-raw",
        "Consulta SQL crua com parâmetro da requisição",
        "high",
        "pagamentos/views.py",
        57,
        1,
        fixed=4,
        cwe=("CWE-89",),
    ),
    F(
        "pag",
        "semgrep",
        "sast",
        "python.lang.security.deserialization.pickle.avoid-pickle",
        "Desserialização de dados com pickle",
        "high",
        "pagamentos/fila.py",
        31,
        4,
        fixed=5,
        reopened=8,
        cwe=("CWE-502",),
    ),
    F(
        "pag",
        "semgrep",
        "sast",
        "python.requests.security.audit.ssrf-requests",
        "Requisição para URL informada pelo cliente (SSRF)",
        "high",
        "pagamentos/webhooks.py",
        72,
        11,
        cwe=("CWE-918",),
    ),
    F(
        "pag",
        "semgrep",
        "sast",
        "python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-md5",
        "Uso de MD5",
        "medium",
        "pagamentos/cache.py",
        12,
        0,
        cwe=("CWE-328",),
        triage=(
            "false_positive",
            "MD5 usado só como chave de cache, nunca para senha ou assinatura.",
            2,
        ),
    ),
    F(
        "pag",
        "semgrep",
        "sast",
        "python.flask.security.audit.debug-enabled",
        "Modo debug ligado na configuração",
        "medium",
        "config.py",
        8,
        3,
        fixed=7,
        cwe=("CWE-489",),
    ),
    # secrets
    F(
        "loja",
        "gitleaks",
        "secrets",
        "aws-access-token",
        "Chave de acesso da AWS no código",
        "critical",
        "config/deploy.yml",
        14,
        3,
        fixed=4,
    ),
    F(
        "loja",
        "gitleaks",
        "secrets",
        "generic-api-key",
        "Chave de API da transportadora no código",
        "high",
        "src/integracoes/frete.js",
        7,
        12,
    ),
    F(
        "pag",
        "gitleaks",
        "secrets",
        "stripe-access-token",
        "Chave do Stripe em arquivo de teste",
        "critical",
        "tests/fixtures/cobranca.json",
        5,
        8,
        triage=("false_positive", "Chave do modo sandbox, sem acesso a cobranças reais.", 8),
    ),
    F(
        "pag",
        "gitleaks",
        "secrets",
        "private-key",
        "Chave privada versionada no repositório",
        "critical",
        "deploy/chave-assinatura.pem",
        1,
        11,
    ),
    # dependencies (real public CVEs, fictitious projects)
    F(
        "loja",
        "trivy",
        "sca",
        "CVE-2021-23337",
        "lodash: injeção de comando via template",
        "high",
        "package-lock.json",
        None,
        0,
        fixed=5,
        cve="CVE-2021-23337",
        package="lodash",
        installed="4.17.20",
        fixed_version="4.17.21",
    ),
    F(
        "loja",
        "trivy",
        "sca",
        "CVE-2023-45857",
        "axios: token XSRF enviado a outros hosts",
        "medium",
        "package-lock.json",
        None,
        2,
        fixed=8,
        cve="CVE-2023-45857",
        package="axios",
        installed="1.5.1",
        fixed_version="1.6.0",
    ),
    F(
        "loja",
        "trivy",
        "sca",
        "CVE-2024-29041",
        "express: redirecionamento aberto",
        "medium",
        "package-lock.json",
        None,
        6,
        cve="CVE-2024-29041",
        package="express",
        installed="4.18.2",
        fixed_version="4.19.2",
    ),
    F(
        "loja",
        "trivy",
        "sca",
        "CVE-2022-25883",
        "semver: expressão regular lenta (ReDoS)",
        "medium",
        "package-lock.json",
        None,
        4,
        cve="CVE-2022-25883",
        package="semver",
        installed="7.3.7",
        fixed_version="7.5.2",
        triage=(
            "accepted_risk",
            "Dependência só de build, não roda em produção. Rever em 90 dias.",
            5,
        ),
    ),
    F(
        "pag",
        "trivy",
        "sca",
        "CVE-2023-32681",
        "requests: cabeçalho de proxy vazado em redirect",
        "medium",
        "requirements.txt",
        None,
        0,
        fixed=3,
        cve="CVE-2023-32681",
        package="requests",
        installed="2.28.1",
        fixed_version="2.31.0",
    ),
    F(
        "pag",
        "trivy",
        "sca",
        "CVE-2024-35195",
        "requests: verificação TLS desligada na sessão",
        "medium",
        "requirements.txt",
        None,
        5,
        fixed=9,
        cve="CVE-2024-35195",
        package="requests",
        installed="2.31.0",
        fixed_version="2.32.0",
    ),
    F(
        "pag",
        "trivy",
        "sca",
        "CVE-2023-50782",
        "cryptography: ataque Bleichenbacher em RSA",
        "high",
        "requirements.txt",
        None,
        7,
        cve="CVE-2023-50782",
        package="cryptography",
        installed="41.0.7",
        fixed_version="42.0.0",
    ),
    F(
        "pag",
        "trivy",
        "sca",
        "CVE-2024-6345",
        "setuptools: execução de código via package_index",
        "high",
        "requirements.txt",
        None,
        9,
        fixed=12,
        cve="CVE-2024-6345",
        package="setuptools",
        installed="65.5.0",
        fixed_version="70.0.0",
    ),
    F(
        "pag",
        "trivy",
        "sca",
        "CVE-2023-30861",
        "flask: cookie de sessão em cache compartilhado",
        "high",
        "requirements.txt",
        None,
        1,
        fixed=2,
        cve="CVE-2023-30861",
        package="flask",
        installed="2.2.3",
        fixed_version="2.2.5",
    ),
    # infrastructure as code
    F(
        "loja",
        "trivy",
        "iac",
        "DS002",
        "Imagem do container roda como root",
        "medium",
        "Dockerfile",
        1,
        0,
    ),
    F(
        "loja",
        "trivy",
        "iac",
        "KSV014",
        "Container sem sistema de arquivos somente leitura",
        "low",
        "k8s/deploy.yaml",
        20,
        3,
    ),
    F(
        "pag",
        "trivy",
        "iac",
        "AVD-AWS-0086",
        "Bucket S3 sem bloqueio de acesso público",
        "high",
        "infra/s3.tf",
        12,
        2,
        fixed=4,
    ),
    F(
        "pag",
        "trivy",
        "iac",
        "AVD-AWS-0107",
        "Security group aberto para a internet na porta 22",
        "high",
        "infra/rede.tf",
        30,
        10,
    ),
]


def _sha(seed: str, n: int = 40) -> str:
    return hashlib.sha256(seed.encode()).hexdigest()[:n]


class _Seeder:
    def __init__(self, c: Connection, org_id: uuid.UUID, admin: uuid.UUID, now: datetime):
        self.c = c
        self.org = org_id
        self.admin = admin
        self.now = now
        self.people: dict[str, uuid.UUID] = {"admin": admin}

    def at(self, week: float, hours: float = 0) -> datetime:
        """Week 13 is two hours ago; week 0 is 91 days earlier."""
        return self.now - timedelta(days=7 * (WEEKS - 1 - week), hours=2 - hours)

    def sql(self, q: str, **p: Any) -> Any:
        return self.c.execute(text(q), p)

    def audit(
        self,
        when: datetime,
        actor: uuid.UUID | str,
        action: str,
        target: str | None,
        detail: dict[str, Any] | None = None,
    ) -> None:
        self.sql(
            "INSERT INTO audit_event (org_id, actor, action, target, detail, occurred_at) "
            "VALUES (:o, :a, :act, :t, CAST(:d AS jsonb), :w)",
            o=self.org,
            a=str(actor),
            act=action,
            t=target,
            d=json.dumps(detail or {}),
            w=when,
        )

    def organization(self, name: str) -> None:
        created = self.at(0, -72)
        self.sql(
            "INSERT INTO organization (id, name, mfa_required, demo, created_at) "
            "VALUES (:o, :n, true, true, :w)",
            o=self.org,
            n=name,
            w=created,
        )
        self.sql(
            "INSERT INTO membership (org_id, user_id, role, created_at, updated_at) "
            "VALUES (:o, :u, 'org_admin', :w, :w)",
            o=self.org,
            u=self.admin,
            w=created,
        )
        self.audit(created, self.admin, "org.create", str(self.org), {"name": name})
        self.sql(
            "INSERT INTO org_entitlement (org_id, max_code_repositories, updated_by) "
            "VALUES (:o, 3, :u)",
            o=self.org,
            u=self.admin,
        )
        for i, p in enumerate(PEOPLE):
            uid = uuid.uuid4()
            sub = uuid.uuid4().hex
            for k, v in (("user_id", str(uid)), ("oidc_iss", ISSUER), ("oidc_sub", sub)):
                self.sql("SELECT set_config(:k, :v, true)", k=f"app.{k}", v=v)
            self.sql(
                "INSERT INTO app_user (id, issuer, subject, email, email_verified, display_name, "
                "created_at) VALUES (:id, :i, :s, :e, false, :n, :w)",
                id=uid,
                i=ISSUER,
                s=sub,
                e=p.email,
                n=p.name,
                w=self.at(0, -48 + i),
            )
            joined = self.at(0, -48 + i)
            self.sql(
                "INSERT INTO membership (org_id, user_id, role, created_at, updated_at) "
                "VALUES (:o, :u, :r, :w, :w)",
                o=self.org,
                u=uid,
                r=p.role,
                w=joined,
            )
            self.audit(
                joined, self.admin, "invitation.create", None, {"email": p.email, "role": p.role}
            )
            self.audit(
                joined + timedelta(hours=3), uid, "invitation.accept", None, {"role": p.role}
            )
            self.people[p.key] = uid
        for k in ("user_id", "oidc_iss", "oidc_sub"):
            self.sql("SELECT set_config(:k, '', true)", k=f"app.{k}")

    def inventory(self) -> dict[str, uuid.UUID]:
        when = self.at(0, -24)
        systems: list[uuid.UUID] = []
        for name, crit, data, biz, tech in SYSTEMS:
            sid = uuid.uuid4()
            systems.append(sid)
            self.sql(
                "INSERT INTO system (id, org_id, name, description, criticality, "
                "data_classification, business_owner_id, technical_owner_id, created_at, "
                "updated_at) VALUES (:id, :o, :n, :d, :c, :dc, :b, :t, :w, :w)",
                id=sid,
                o=self.org,
                n=name,
                d=DESCRIPTION,
                c=crit,
                dc=data,
                b=self.people.get(biz or ""),
                t=self.people.get(tech or ""),
                w=when,
            )
            for kind, who in (("business", biz), ("technical", tech)):
                if who:
                    self.sql(
                        "INSERT INTO system_owner_event (org_id, system_id, owner_kind, user_id, "
                        "changed_by, changed_at) VALUES (:o, :s, :k, :u, :a, :w)",
                        o=self.org,
                        s=sid,
                        k=kind,
                        u=self.people[who],
                        a=self.admin,
                        w=when,
                    )
            self.audit(when, self.admin, "system.create", str(sid), {"name": name})
        self.sql(
            "INSERT INTO system_assignment (org_id, system_id, user_id, assigned_at, assigned_by) "
            "VALUES (:o, :s, :u, :w, :a)",
            o=self.org,
            s=systems[1],
            u=self.people["diego"],
            w=when,
            a=self.admin,
        )
        self.audit(
            when,
            self.admin,
            "system.assign",
            str(systems[1]),
            {"user_id": str(self.people["diego"])},
        )
        assets: dict[str, uuid.UUID] = {}
        for key, kind, name, ext, links in ASSETS:
            aid = uuid.uuid4()
            assets[key] = aid
            provider = "github" if ext.startswith("github:") else "manual"
            self.sql(
                "INSERT INTO asset (id, org_id, kind, provider, external_id, name, coverage, "
                "created_at, updated_at) VALUES (:id, :o, :k, :p, :e, :n, :cov, :w, :w)",
                id=aid,
                o=self.org,
                k=kind,
                p=provider,
                e=ext,
                n=name,
                w=when,
                cov="monitored" if key in ("loja", "pag") else "not_monitored",
            )
            self.audit(when, self.admin, "asset.create", str(aid), {"name": name, "kind": kind})
            for i in links:
                self.sql(
                    "INSERT INTO system_asset (org_id, system_id, asset_id, linked_at, linked_by) "
                    "VALUES (:o, :s, :a, :w, :u)",
                    o=self.org,
                    s=systems[i],
                    a=aid,
                    w=when,
                    u=self.admin,
                )
                self.audit(
                    when, self.admin, "system.asset_link", str(systems[i]), {"asset_id": str(aid)}
                )
        self.systems = systems
        return assets

    def policies(self) -> None:
        pid = uuid.uuid4()
        monitor = [
            {
                "module": m,
                "severities": ["CRITICAL", "HIGH"],
                "branches": ["main"],
                "baseline": "differential",
                "mode": "monitor",
            }
            for m in ("sast", "sca", "secrets", "iac")
        ]
        enforce = [
            dict(r, mode="enforce") if r["module"] in ("secrets", "sast") else r for r in monitor
        ]
        self.sql(
            "INSERT INTO policy (id, org_id, scope_type, current_version, created_at, updated_at) "
            "VALUES (:id, :o, 'org', 2, :w1, :w2)",
            id=pid,
            o=self.org,
            w1=self.at(0, -20),
            w2=self.at(9, -30),
        )
        for v, rules, comment, who, when in (
            (1, monitor, "Começar só observando Critical e High.", "carla", self.at(0, -20)),
            (
                2,
                enforce,
                "Bloquear segredos e SAST Critical/High em PR para main.",
                "carla",
                self.at(9, -30),
            ),
        ):
            self.sql(
                "INSERT INTO policy_version (org_id, policy_id, version, rules, comment, "
                "created_by, created_at) VALUES (:o, :p, :v, CAST(:r AS jsonb), :c, :u, :w)",
                o=self.org,
                p=pid,
                v=v,
                r=json.dumps(rules),
                c=comment,
                u=self.people[who],
                w=when,
            )
            self.audit(
                when,
                self.people[who],
                "policy.version",
                "org:org",
                {
                    "version": v,
                    "modules": [r["module"] for r in rules],
                    "high_only_confirmed": [],
                    "enforced": [r["module"] for r in rules if r["mode"] == "enforce"],
                    "state": "applied",
                },
            )

    def code(self, assets: dict[str, uuid.UUID]) -> None:
        repos: dict[str, uuid.UUID] = {}
        tokens: dict[str, uuid.UUID] = {}
        for key in ("loja", "pag"):
            rid, tid = uuid.uuid4(), uuid.uuid4()
            when = self.at(0, -12)
            self.sql(
                "INSERT INTO code_repository (id, org_id, asset_id, enabled_at, enabled_by, "
                "last_scan_at) VALUES (:id, :o, :a, :w, :u, :last)",
                id=rid,
                o=self.org,
                a=assets[key],
                w=when,
                u=self.people["carla"],
                last=self.at(WEEKS - 1),
            )
            # The token value is never known: the presenter rotates it to show the flow.
            self.sql(
                "INSERT INTO ingest_token (id, org_id, code_repository_id, token_hash, prefix, "
                "created_by, created_at, last_used_at) VALUES (:id, :o, :r, :h, :p, :u, :w, :l)",
                id=tid,
                o=self.org,
                r=rid,
                h=hashlib.sha256(uuid.uuid4().bytes).hexdigest(),
                p=f"acp_ing_{_sha(str(tid), 4)}",
                u=self.people["carla"],
                w=when,
                l=self.at(WEEKS - 1),
            )
            self.audit(
                when,
                self.people["carla"],
                "code.repository_enable",
                str(rid),
                {"asset_id": str(assets[key]), "default_branch": "main"},
            )
            repos[key], tokens[key] = rid, tid

        scans: dict[tuple[str, str, int], uuid.UUID] = {}
        ids: dict[F, uuid.UUID] = {f: uuid.uuid4() for f in FINDINGS}
        for week in range(WEEKS):
            for key in ("loja", "pag"):
                summary = []
                for tool, (version, cats) in TOOLS.items():
                    mine = [f for f in FINDINGS if f.repo == key and f.tool == tool]
                    new = sum(1 for f in mine if f.detected == week)
                    fixed = sum(1 for f in mine if f.fixed == week)
                    reopened = sum(1 for f in mine if f.reopened == week)
                    total = sum(1 for f in mine if f.present(week))
                    sid = uuid.uuid4()
                    scans[(key, tool, week)] = sid
                    when = self.at(week, {"semgrep": 0, "gitleaks": 0.02, "trivy": 0.05}[tool])
                    self.sql(
                        "INSERT INTO scan (id, org_id, code_repository_id, asset_id, tool, "
                        "tool_version, categories, source, actor, commit_sha, ref, results_total, "
                        "new_count, reopened_count, fixed_count, received_at) VALUES (:id, :o, "
                        ":r, :a, :t, :tv, :c, 'ci', :actor, :sha, 'refs/heads/main', :tot, :n, "
                        ":ro, :fx, :w)",
                        id=sid,
                        o=self.org,
                        r=repos[key],
                        a=assets[key],
                        t=tool,
                        tv=version,
                        c=cats,
                        actor=f"ingest_token:{tokens[key]}",
                        sha=_sha(f"{key}:{week}"),
                        tot=total,
                        n=new,
                        ro=reopened,
                        fx=fixed,
                        w=when,
                    )
                    summary.append(
                        {
                            "tool": tool,
                            "results": total,
                            "new": new,
                            "fixed": fixed,
                            "reopened": reopened,
                        }
                    )
                self.audit(
                    self.at(week, 0.1),
                    f"ingest_token:{tokens[key]}",
                    "code.scan_ingest",
                    str(repos[key]),
                    {"source": "ci", "commit": _sha(f"{key}:{week}"), "scans": summary},
                )

        last = WEEKS - 1
        for f in FINDINGS:
            fid = ids[f]
            first = scans[(f.repo, f.tool, f.detected)]
            open_now = f.present(last)
            if open_now:
                last_scan, last_seen = scans[(f.repo, f.tool, last)], self.at(last)
            else:
                assert f.fixed is not None
                last_scan, last_seen = scans[(f.repo, f.tool, f.fixed)], self.at(f.fixed - 1)
            status = "open" if open_now else "fixed"
            triaged_by = triaged_at = reason = None
            if f.triage:
                status, reason, tweek = f.triage
                triaged_by, triaged_at = self.people["carla"], self.at(tweek, 5)
            self.sql(
                "INSERT INTO finding (id, org_id, asset_id, fingerprint, tool, category, rule_id, "
                "title, message, severity, path, start_line, end_line, cwe, cve, package, "
                "installed_version, fixed_version, help_uri, status, first_seen_at, last_seen_at, "
                "first_scan_id, last_scan_id, fixed_at, triage_reason, triaged_by, triaged_at, "
                "version) VALUES (:id, :o, :a, :fp, :tool, :cat, :rule, :title, :msg, :sev, "
                ":path, :line, :line, :cwe, :cve, :pkg, :iv, :fv, :help, :status, :first_at, "
                ":last_at, :first, :last, :fixed_at, :reason, :tby, :tat, :ver)",
                id=fid,
                o=self.org,
                a=assets[f.repo],
                fp=f.fingerprint,
                tool=f.tool,
                cat=f.category,
                rule=f.rule,
                title=f.title,
                msg=f"{f.title} (exemplo).",
                sev=f.severity,
                path=f.path,
                line=f.line,
                cwe=list(f.cwe),
                cve=f.cve,
                pkg=f.package,
                iv=f.installed,
                fv=f.fixed_version,
                help=(AVD + f.cve.lower())
                if f.cve
                else (SEMGREP + f.rule if f.tool == "semgrep" else None),
                status=status,
                first_at=self.at(f.detected),
                last_at=last_seen,
                first=first,
                last=last_scan,
                fixed_at=self.at(f.fixed) if status == "fixed" and f.fixed is not None else None,
                reason=reason,
                tby=triaged_by,
                tat=triaged_at,
                ver=1 + (f.fixed is not None) + (f.reopened is not None) + (f.triage is not None),
            )
            actor = f"ingest_token:{tokens[f.repo]}"
            events: list[tuple[datetime, str, str | None, str, str, uuid.UUID | None, str | None]]
            events = [(self.at(f.detected), "detected", None, "open", actor, first, None)]
            if f.fixed is not None:
                events.append(
                    (
                        self.at(f.fixed),
                        "fixed",
                        "open",
                        "fixed",
                        actor,
                        scans[(f.repo, f.tool, f.fixed)],
                        None,
                    )
                )
            if f.reopened is not None:
                events.append(
                    (
                        self.at(f.reopened),
                        "reopened",
                        "fixed",
                        "open",
                        actor,
                        scans[(f.repo, f.tool, f.reopened)],
                        None,
                    )
                )
            if f.triage and triaged_at:
                events.append(
                    (
                        triaged_at,
                        "triaged",
                        "open",
                        f.triage[0],
                        str(self.people["carla"]),
                        None,
                        f.triage[1],
                    )
                )
                self.audit(
                    triaged_at,
                    self.people["carla"],
                    "finding.triage",
                    str(fid),
                    {"from": "open", "to": f.triage[0]},
                )
            for when, kind, frm, to, who, scan, why in events:
                self.sql(
                    "INSERT INTO finding_event (org_id, finding_id, kind, from_status, to_status, "
                    "reason, actor, scan_id, occurred_at) VALUES (:o, :f, :k, :fr, :to, :r, :a, "
                    ":s, :w)",
                    o=self.org,
                    f=fid,
                    k=kind,
                    fr=frm,
                    to=to,
                    r=why,
                    a=who,
                    s=scan,
                    w=when,
                )
        self.gate_checks(repos, assets, tokens)
        self.sql("SELECT acp_refresh_code_usage(:o)", o=self.org)

    def gate_checks(
        self,
        repos: dict[str, uuid.UUID],
        assets: dict[str, uuid.UUID],
        tokens: dict[str, uuid.UUID],
    ) -> None:
        def item(
            mode: str,
            module: str,
            sev: str,
            rule: str,
            title: str,
            path: str,
            line: int | None,
            system: str,
        ) -> dict[str, Any]:
            return {
                "mode": mode,
                "module": module,
                "severity": sev,
                "rule_id": rule,
                "title": title,
                "path": path,
                "start_line": line,
                "system": system,
            }

        loja, pag = SYSTEMS[0][0], SYSTEMS[1][0]
        checks = [
            # (repo, week, hours, tool, branch, items)
            ("loja", 10, 26, "semgrep", "main", []),
            (
                "pag",
                10,
                50,
                "gitleaks",
                "main",
                [
                    item(
                        "enforce",
                        "secrets",
                        "critical",
                        "private-key",
                        "Chave privada versionada no repositório",
                        "deploy/chave-assinatura.pem",
                        1,
                        pag,
                    )
                ],
            ),
            (
                "pag",
                11,
                20,
                "semgrep",
                "main",
                [
                    item(
                        "enforce",
                        "sast",
                        "high",
                        "python.requests.security.audit.ssrf-requests",
                        "Requisição para URL informada pelo cliente (SSRF)",
                        "pagamentos/webhooks.py",
                        72,
                        pag,
                    )
                ],
            ),
            (
                "loja",
                11,
                30,
                "trivy",
                "main",
                [
                    item(
                        "monitor",
                        "sca",
                        "high",
                        "CVE-2024-6345",
                        "setuptools: execução de código via package_index",
                        "requirements.txt",
                        None,
                        loja,
                    )
                ],
            ),
            ("loja", 12, 8, "semgrep", "main", []),
            (
                "loja",
                12,
                30,
                "gitleaks",
                "main",
                [
                    item(
                        "enforce",
                        "secrets",
                        "high",
                        "generic-api-key",
                        "Chave de API da transportadora no código",
                        "src/integracoes/frete.js",
                        7,
                        loja,
                    )
                ],
            ),
            ("pag", 12, 60, "semgrep", "release/2026-12", []),
            ("loja", 12, 100, "semgrep", "main", []),
            ("pag", 12, 120, "trivy", "main", []),
        ]
        for n, (key, week, hours, tool, branch, items) in enumerate(checks):
            blocking = sum(1 for i in items if i["mode"] == "enforce")
            when = self.at(week, hours)
            gid = uuid.uuid4()
            self.sql(
                "INSERT INTO gate_check (id, org_id, code_repository_id, asset_id, tool, "
                "tool_version, branch, commit_sha, decision, results_total, blocking_count, "
                "monitor_count, items, actor, received_at) VALUES (:id, :o, :r, :a, :t, :tv, :b, "
                ":sha, :d, :tot, :blk, :mon, CAST(:items AS jsonb), :actor, :w)",
                id=gid,
                o=self.org,
                r=repos[key],
                a=assets[key],
                t=tool,
                tv=TOOLS[tool][0],
                b=branch,
                sha=_sha(f"pr:{n}"),
                d="block" if blocking else "pass",
                tot=len(items) + 2,
                blk=blocking,
                mon=len(items) - blocking,
                items=json.dumps(items),
                actor=f"ingest_token:{tokens[key]}",
                w=when,
            )
            if blocking:
                self.audit(
                    when,
                    f"ingest_token:{tokens[key]}",
                    "code.gate_block",
                    str(repos[key]),
                    {
                        "tool": tool,
                        "branch": branch,
                        "blocking": blocking,
                        "commit": _sha(f"pr:{n}"),
                    },
                )


def find_admin(c: Connection, email: str) -> uuid.UUID | None:
    rows = c.execute(
        text(
            "SELECT id FROM app_user WHERE lower(email) = lower(:e) AND email_verified "
            "AND disabled_at IS NULL"
        ),
        {"e": email},
    ).all()
    return uuid.UUID(str(rows[0].id)) if len(rows) == 1 else None


def existing(c: Connection, name: str) -> list[uuid.UUID]:
    return [
        uuid.UUID(str(r))
        for r in c.execute(
            text("SELECT id FROM organization WHERE demo AND name = :n"), {"n": name}
        ).scalars()
    ]


def create(
    c: Connection, admin: uuid.UUID, name: str = DEFAULT_NAME, now: datetime | None = None
) -> uuid.UUID:
    """Build the demonstration organization. The caller owns the transaction."""
    org_id = uuid.uuid4()
    c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": str(org_id)})
    s = _Seeder(c, org_id, admin, now or datetime.now(UTC))
    s.organization(name)
    assets = s.inventory()
    s.policies()
    s.code(assets)
    s.audit(s.now, admin, "demo.load", str(org_id), {"demo": True, "findings": len(FINDINGS)})
    c.execute(text("SELECT set_config('app.org_id', '', true)"))
    return org_id


def replace(c: Connection, name: str) -> int:
    """Delete demonstration organizations with this name (never a real one)."""
    n = 0
    for org_id in existing(c, name):
        p = org_purge.plan(c, org_id)
        if p is not None and p.demo:
            org_purge.purge(c, p)
            n += 1
    c.execute(text("SELECT set_config('app.purge_org', '', true)"))
    return n
