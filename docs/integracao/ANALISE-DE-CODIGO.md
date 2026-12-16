# Análise de código: como conectar o repositório

Versão 1, 16/12/2026. Para o time do cliente (AppSec, tech lead ou quem cuida da CI). Decisão de arquitetura no [ADR-0021](../adr/0021-analise-de-codigo-pela-ci.md).

## Como funciona

1. A **CI do seu repositório** roda três scanners open source:
   - **Semgrep:** falhas no código (SQL injection, XSS, desserialização etc.).
   - **Gitleaks:** chaves, tokens e senhas commitados.
   - **Trivy:** dependências com CVE conhecida e configuração insegura de Dockerfile, Terraform e Kubernetes.
2. Cada scanner gera um relatório **SARIF**. A CI envia esses relatórios para a plataforma com um **token de envio**.
3. A plataforma mostra as vulnerabilidades em **Vulnerabilidades**, ligadas ao repositório e aos sistemas dele.

**Seu código não sai da sua CI.** A plataforma recebe só o relatório e não guarda trechos de código nem o valor de segredos encontrados. O relatório original também não é guardado.

## Passo a passo (10 minutos)

1. **Cadastre o repositório** em Inventário, se ainda não estiver lá, e ligue-o a um sistema.
2. Em **Análise de código**, escolha o repositório, confirme a branch padrão (`main`, por exemplo) e clique em **Conectar e gerar token**.
3. **Copie o token** (começa com `acp_ing_`). Ele aparece uma vez só.
4. No GitHub: **Settings > Secrets and variables > Actions > New repository secret**, nome `ACP_INGEST_TOKEN`, valor = o token.
5. **Copie o workflow** mostrado na tela para `.github/workflows/appsec-control-plane.yml` (modelo em [`github-actions.yml`](github-actions.yml), com `SEU_DOMINIO` no lugar do endereço real).
6. Faça push na branch padrão. Em poucos minutos as vulnerabilidades aparecem.

O workflow roda a cada push na branch padrão, toda segunda-feira de manhã e quando alguém clica em **Run workflow**.

Quer ver antes de mexer na CI? Rode os scanners na sua máquina e use **Enviar arquivo SARIF** na tela.

## Regras importantes

- **Só a branch padrão conta.** Envios de outra branch são recusados (`ref_not_default_branch`), para um pull request não marcar nada como corrigido.
- **Corrigida é automático.** Se um scanner deixa de encontrar uma vulnerabilidade na branch padrão, ela fica **Corrigida**. Se volta, fica **Aberta** de novo. Cada scanner só fecha o que é dele.
- **Triagem com motivo.** Risco aceito e falso positivo exigem motivo, ficam com nome e data e vão para a auditoria. Continuam assim enquanto o scanner reportar.
- **Nada bloqueia merge** nesta versão. O resultado vem da sua CI e não é atestado por nós.
- **POC: 1 repositório**, com todas as funcionalidades. Para trocar, desconecte o atual (o histórico fica guardado) e conecte outro.

## O token de envio

- Só envia resultados daquele repositório. Não lê nada da plataforma.
- Guardamos apenas um hash. Se perder, gere outro em **Gerar novo token**: o anterior para na hora.
- Desconectar o repositório ou retirá-lo do inventário revoga o token.

## Outras CIs

Qualquer CI serve. O envio é um `POST` com o SARIF no corpo:

```sh
curl -sS --fail-with-body -X POST \
  "https://SEU_DOMINIO/api/v1/ingest/sarif?commit=$COMMIT_SHA&ref=$BRANCH" \
  -H "Authorization: Bearer $ACP_INGEST_TOKEN" \
  -H "Content-Type: application/sarif+json" \
  --data-binary @semgrep.sarif
```

GitLab CI: use as mesmas imagens num job com `image: docker:27` e serviço `docker:27-dind`, ou rode cada scanner com `image:` própria (`semgrep/semgrep`, `ghcr.io/gitleaks/gitleaks`, `aquasec/trivy`) e troque `$GITHUB_SHA` e `$GITHUB_REF_NAME` por `$CI_COMMIT_SHA` e `$CI_COMMIT_REF_NAME`.

Outros scanners que geram SARIF 2.1.0 (CodeQL, Bandit, Checkov…) também são aceitos e entram como código (SAST), a não ser que as tags digam dependência, IaC ou segredo.

## Segurança da sua CI

- As imagens dos scanners estão fixadas por versão. Para mais segurança, fixe também por digest (`imagem@sha256:...`). Em 2026 houve um ataque de cadeia de suprimentos contra o Trivy (CVE-2026-33634); confira o digest publicado pelo projeto antes de atualizar.
- O workflow usa `permissions: contents: read` e `persist-credentials: false`.
- O Gitleaks roda com `--redact`.

## Respostas de erro

| Código | O que fazer |
|---|---|
| 401 `invalid_token` | Token errado, trocado ou repositório desconectado. Gere outro e atualize o segredo. |
| 413 `report_too_large` | Relatório acima de 20 MB. Divida por pasta ou reduza regras. |
| 422 `ref_not_default_branch` | Envie só da branch padrão ou ajuste a branch padrão na tela. |
| 422 `sarif_*` | O arquivo não é SARIF 2.1.0 válido, o scanner falhou ou há mais de 10 mil resultados. |
