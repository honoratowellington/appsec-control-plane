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

> O `docker compose` ainda não foi executado em Windows nem no CI. Os testes abaixo foram executados em Linux.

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

O piloto v0.2 continua funcionando como antes, a partir de `legacy/v0.2` (ver o README dele).
