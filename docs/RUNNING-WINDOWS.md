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
