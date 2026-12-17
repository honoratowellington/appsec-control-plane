# Ambiente de demonstração

Uma organização fictícia, pronta para apresentar a plataforma: "Demonstração · Loja Exemplo", com 13 semanas de histórico. Todas as telas têm conteúdo: Visão geral, Sistemas, Inventário, Vulnerabilidades (com prazos vencidos, corrigidas, reabertas, risco aceito e falso positivo), Métricas (tendência e tempo médio para corrigir), Análise de código (2 repositórios, análises semanais de Semgrep, Gitleaks e Trivy, checks de pull request bloqueados e aprovados), Central de políticas (versão 1 em monitor, versão 2 bloqueando segredos e SAST) e Auditoria.

Tudo é inventado e marcado como tal: uma faixa amarela em todas as páginas diz que é demonstração. Pessoas (Carla, Diego, Paula) têm e-mails `.example` e não conseguem entrar. As vulnerabilidades de dependências usam CVEs públicos reais (lodash, axios, requests...) para o relatório parecer de verdade; os projetos, caminhos e commits são fictícios.

## Criar

Você precisa ter entrado na plataforma uma vez com a sua conta. Na VPS, em `/opt/acp`:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env run --rm --no-deps -T migrate \
  python -m acp.cli demo create --admin-email voce@honorato-cyber.com.br
```

Você vira Administrador da organização de demonstração e ela aparece no seletor de organizações. As datas são relativas ao momento da criação: recrie antes de cada apresentação para o histórico terminar "hoje".

## Recriar e apagar

- `demo create ... --replace` apaga a demonstração com o mesmo nome e cria outra. Só apaga organizações marcadas como demonstração, nunca a de um cliente, e mantém a sua conta.
- `python -m acp.cli org delete --org-id <uuid> --confirm-name "Demonstração · Loja Exemplo" --reason "..." --yes` apaga sem exigir contrato encerrado nem exportação.
- `--name "Demonstração · Cliente X"` cria outra com outro nome, se quiser uma por cliente.

## Durante a apresentação

Bons pontos para mostrar, nessa ordem: Visão geral (números e atividade recente), Métricas (vencidas, tendência, relatório em PDF), uma vulnerabilidade reaberta (`pickle` na busca) com o histórico, Análise de código (checks de PR bloqueados e o workflow da CI), Central de políticas (as duas versões) e Auditoria. "Gerar novo token" funciona e mostra o token uma vez; o envio real de SARIF também funciona se você quiser demonstrar ao vivo com o workflow.

Só o operador marca uma organização como demonstração: o banco recusa a mudança vinda da aplicação (migração 0013).
