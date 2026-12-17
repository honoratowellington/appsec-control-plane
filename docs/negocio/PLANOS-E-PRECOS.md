# Planos e preços (proposta v1)

Data: 16/12/2026 · Status: rascunho para decisão

## Resumo

- Cobrar **por desenvolvedor ativo** (commit nos últimos 90 dias), como fazem Snyk, Semgrep e GitHub.
- O produto é um **painel de controle de AppSec**, não um scanner. Ele organiza o que os scanners acham. Por isso o preço fica **bem abaixo** dos scanners: algo entre 1/3 e 1/2 do valor deles.
- Vender **em reais, com nota fiscal, Pix e boleto**. Ferramenta paga em dólar custa ao cliente brasileiro mais do que a etiqueta mostra.
- Ter uma oferta separada para o seu perfil de consultor: **plataforma + horas de consultoria por um valor fixo mensal**.

## O que a concorrência cobra hoje

Câmbio de referência: **R$ 5,75** (fechamento perto de 11/12/2026).

| Ferramenta | Preço de tabela | Em reais |
|---|---|---|
| Snyk Team | a partir de US$ 25/mês, times de até 10 devs | ~R$ 144 |
| Semgrep Teams (só Code) | US$ 30/contribuidor/mês | ~R$ 172/dev |
| Semgrep Code + Supply Chain + Secrets | US$ 75/contribuidor/mês | ~R$ 431/dev |
| GitHub Code Security | US$ 30/committer ativo/mês | ~R$ 172/dev |
| GitHub Secret Protection | US$ 19/committer ativo/mês | ~R$ 109/dev |
| Aikido Basic | US$ 300/mês por 10 usuários | ~R$ 1.725 (R$ 172/dev) |
| Aikido Pro | US$ 600/mês por 10 usuários | ~R$ 3.450 |
| SonarQube Cloud Team | US$ 34/mês por 100 mil linhas | ~R$ 195 |

Notas:

- Todos têm **plano grátis**: Semgrep até 10 contribuidores, Aikido 2 usuários, Sonar até 50 mil linhas, Snyk com limite de testes.
- **SSO e trilha de auditoria** quase sempre ficam no plano Enterprise. Isso é um espaço para nós.
- O preço por dev ativo em 90 dias é o padrão do mercado. O cliente já entende esse modelo.
- Os valores do GitHub são de março de 2025. Não achei uma página de 2026 que os confirme.
- O Aikido baixou os preços em 05/12/2026. Fontes mais antigas mostram valores maiores.

### O custo escondido do software em dólar

A empresa brasileira que paga SaaS de fora também paga IOF no cartão e, se fizer remessa, impostos de importação de serviço. Na prática, o valor final sobe bastante (estimativa: entre 10% e 40%, conforme a forma de pagamento). Confirmar com um contador antes de usar esse número em material de venda.

Faturar em reais, com nota fiscal, é um argumento de venda forte para compras e para o financeiro.

## Proposta de planos

### POC (grátis)

- 30 dias, 1 organização, até 10 devs, todos os recursos.
- Segue o roteiro e o termo de `docs/poc/`.
- Meta: virar Starter ou Pro no fim da POC.

### Starter: R$ 49 por dev/mês

- Inventário de sistemas e ativos.
- Políticas em modo monitor.
- Trilha de auditoria (os concorrentes cobram por isso no Enterprise).
- Mínimo de 10 devs (R$ 490/mês). Até 50 devs.

### Pro: R$ 99 por dev/mês

- Tudo do Starter.
- Importa resultados dos scanners (SARIF), inclusive Semgrep, GitHub e Snyk. *(no roadmap, ainda não existe)*
- Políticas em modo bloqueio.
- SSO: login da empresa por SAML (Entra ID, Okta, Google), ativado pela operação (ADR-0023).
- Acesso de consultor externo.
- Mínimo de 20 devs (R$ 1.980/mês).

O Pro só deve ser vendido quando a importação SARIF estiver pronta. Até lá, o Pro vale pelo modo bloqueio, pelo SSO e pelo acesso de consultor.

Comparação: R$ 99 é cerca de US$ 17. Fica abaixo de um único módulo do Semgrep ou do GitHub e funciona ao lado deles, não no lugar deles.

### Enterprise: a partir de R$ 30 mil por ano

- Contrato anual, SLA, ambiente dedicado ou on-premises.
- Dados hospedados no Brasil (ajuda em conversas de LGPD).
- Suporte prioritário.

### Desconto

- **15% no plano anual pago à vista.** Ajuda no caixa.
- Preço de lançamento para os 5 primeiros clientes, travado por 12 meses, em troca de um depoimento ou estudo de caso.

## Oferta de consultor: AppSec gerenciado

Aqui a plataforma é a ferramenta do seu serviço. O cliente compra o resultado, não a licença.

| Pacote | Inclui | Preço/mês |
|---|---|---|
| Essencial | até 30 devs, 8 h de consultoria, relatório mensal | R$ 2.900 |
| Avançado | até 80 devs, 20 h de consultoria, revisão trimestral com a diretoria | R$ 5.900 |

- Contrato mínimo de 6 meses.
- Horas que não forem usadas não acumulam.
- A ideia inicial de R$ 1.500 por organização cobre poucas horas de consultoria. Ela serve como **pacote de entrada** (só plataforma e 2 horas por mês), não como oferta principal.

Valor-hora implícito: R$ 250 a R$ 300, já com a plataforma inclusa. É uma estimativa; ajuste à sua tabela de consultoria.

## Próximos passos

1. Validar os preços com 3 ou 4 potenciais clientes durante as POCs.
2. Confirmar com um contador o custo real do SaaS importado e a tributação da nossa venda.
3. Depois de decidir, criar a página de planos no site.

## Fontes

Consultadas em 16/12/2026.

- [Snyk, planos](https://snyk.io/pricing/)
- [Semgrep, preços](https://semgrep.dev/pricing)
- [GitHub, anúncio de Secret Protection e Code Security (mar/2025)](https://github.blog/changelog/2025-03-04-introducing-github-secret-protection-and-github-code-security/)
- [GitHub, cobrança do Advanced Security](https://docs.github.com/en/billing/concepts/product-billing/github-advanced-security)
- [Aikido, preços (Toolradar, verificado em 13/12/2026)](https://toolradar.com/tools/aikido-security/pricing)
- [Aikido, histórico de preços (PricingSaaS)](https://pricingsaas.com/companies/aikido)
- [SonarQube Cloud, planos](https://www.sonarsource.com/plans-and-pricing/sonarqube-cloud/)
- [SonarQube Cloud, análise de preços (Dupple, 26/11/2026)](https://dupple.com/learn/sonarqube-cloud-pricing)
- [Dólar fecha a R$ 5,74 (Brasil 61, 11/12/2026)](https://brasil61.com/n/preco-do-dolar-fecha-em-alta-de-0-11-a-r-5-74-bras2617608.amp)
