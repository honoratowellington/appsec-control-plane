# Executar no Windows (v0.3 em desenvolvimento)

Pré-requisitos: Docker Desktop com WSL2 (já validado no laboratório), Git, Python 3.12+ e Node.js 22 para desenvolvimento fora de container.

## Stack completa via Docker

```powershell
copy .env.example .env    # edite e troque as duas senhas por valores aleatórios
docker compose up --build
```

- API: http://127.0.0.1:8000/health e http://127.0.0.1:8000/docs
- IdP de desenvolvimento (Keycloak): http://127.0.0.1:8081 (usuário `admin`, senha do `.env`)
- PostgreSQL: 127.0.0.1:5432 (somente loopback)

> O `docker compose` (db, migrate, api) foi executado em Linux em 2026-12-16, incluindo backup, restore e exercício de incidente (`docs/ops/EXERCICIO-2026-12-16.md`). Ainda não foi executado no Docker Desktop do Windows. O Keycloak do compose não foi baixado nesse teste.

## Login local (M1)

O login usa OIDC. Para o navegador e a API enxergarem o mesmo endereço do IdP, rode banco e Keycloak pelo compose e a API no Windows:

```powershell
docker compose up db migrate idp
cd api
python -m venv .venv; .venv\Scripts\activate
pip install -e .
# carrega as variáveis ACP_* do arquivo .env na raiz (copie para api\.env)
copy ..\.env .env
uvicorn acp.main:app --host 127.0.0.1 --port 8000
```

Em outro terminal, `cd web; npm ci; npm run dev` e abra http://127.0.0.1:5173.

No Keycloak (http://127.0.0.1:8081, realm `acp-dev`), crie usuários sintéticos em *Users*, marque *Email verified* e defina senha. Para MFA, adicione a ação *Configure OTP*. Se o Keycloak não enviar o claim `amr`, a API não reconhece o MFA e bloqueia organizações que exigem MFA; nesse caso use `ACP_DEFAULT_MFA_REQUIRED=false` apenas localmente.

Convites: o administrador gera o link em *Administração > Convites* e envia à pessoa. Envio automático por e-mail ainda não existe.

> Este fluxo com Keycloak real ainda não foi executado. Os testes cobrem OIDC com um provedor simulado em processo (assinaturas RSA reais, JWKS, PKCE).

## Owner da plataforma e consultores (M5)

O papel Owner só é concedido pela linha de comando, com as credenciais do migrator. A pessoa precisa ter entrado uma vez antes.

```powershell
cd api; .venv\Scripts\activate
$env:ACP_MIGRATION_DATABASE_URL="postgresql+psycopg://acp_migrator:<senha>@127.0.0.1:5432/acp"
python -m acp.cli platform-role grant --email owner@example.com --role platform_owner
python -m acp.cli platform-role list
python -m acp.cli platform-role revoke --email owner@example.com --role platform_owner
Remove-Item Env:ACP_MIGRATION_DATABASE_URL
```

Depois disso o Owner abre http://127.0.0.1:5173/owner. Consultores são habilitados pelo Owner em *Equipe da operação*, e cada cliente concede o acesso em *Administração > Consultores externos*. O Owner e os consultores sempre precisam de MFA.

## Backup, restore e incidentes (M6)

Com o stack no ar (`docker compose up -d db migrate api`):

```powershell
$env:ACP_PG_SUPERUSER_PASSWORD = "<valor do .env>"
.\ops\backup.ps1                                   # grava em backups\ (fora do git)
.\ops\restore.ps1 -Dump backups\acp-<ts>.dump     # restaura em acp_restore e verifica
.\ops\promote-restore.ps1 -Yes                     # só se a verificação deu "ok": true
```

Se o PowerShell bloquear scripts, rode na mesma janela `Set-ExecutionPolicy -Scope Process Bypass`. Procedimento completo em `docs/ops/BACKUP-RESTORE.md`. Contenção de incidentes (desativar conta, derrubar sessões) em `docs/ops/RUNBOOK-INCIDENTES.md`:

```powershell
docker compose run --rm --no-deps -T migrate python -m acp.cli user disable --email <e-mail> --reason "<motivo>"
```

## Frontend em modo desenvolvimento

```powershell
cd web
npm ci
npm run dev        # http://127.0.0.1:5173 (encaminha /api para a API em :8000)
```

## Testes

```powershell
cd api
python -m venv .venv; .venv\Scripts\activate
pip install -e ".[dev]"
ruff check .; mypy; pytest            # testes de banco exigem ACP_TEST_ADMIN_URL
$env:ACP_TEST_ADMIN_URL="postgresql+psycopg://postgres:<senha do .env>@127.0.0.1:5432/postgres"
pytest -v                             # cria e destrói o banco acp_test

cd ..\web
npm test; npm run typecheck
```

### Testes de navegador e acessibilidade (M4)

Rodam o fluxo completo e o axe (WCAG 2.1 AA) em 390, 1366, 1920, 2560 e 3440 px. Sobem sozinhos a API com um IdP simulado (`api/tests/e2e_server.py`) e o build do frontend. **Apagam e recriam o banco `acp_test`**: use só um PostgreSQL descartável.

```powershell
cd web
npx playwright install chromium
$env:ACP_TEST_ADMIN_URL="postgresql+psycopg://postgres:<senha do .env>@127.0.0.1:5432/postgres"
$env:ACP_E2E_PYTHON="..\api\.venv\Scripts\python.exe"
npm run e2e
```

As portas 8000 e 4173 precisam estar livres. O IdP simulado aprova qualquer identidade sintética: nunca exponha esse servidor fora de 127.0.0.1.

O piloto v0.2 continua funcionando como antes, a partir de `legacy/v0.2` (ver o README dele).
