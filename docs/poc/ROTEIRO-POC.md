# Roteiro da POC — AppSec Control Plane v0.3

Versão 2, 16/12/2026 (inclui análise de código). Documento para o cliente e para nós. Escrito para ler no celular.

## O que é esta POC

Duas semanas para o cliente usar a plataforma inteira e dizer se ela serve: equipe, papéis, inventário de sistemas, políticas e **análise de código de um repositório**. O cliente tem acesso a todas as funcionalidades; o limite da POC é **1 repositório** analisado.

**Como a análise funciona:** a CI do próprio cliente roda Semgrep (código), Gitleaks (segredos) e Trivy (dependências e IaC) e envia só o relatório (SARIF). **O código-fonte não sai da CI do cliente** e a plataforma não guarda trechos de código nem o valor de segredos. Guia em `docs/integracao/ANALISE-DE-CODIGO.md`.

**O que ainda não faz:** não conecta direto ao GitHub ou GitLab (a CI envia), não comenta em pull request e não bloqueia merge. As políticas ficam em modo monitor.

## Quem participa

- **Patrocinador do cliente:** decide no fim se a POC passou.
- **Administrador do cliente:** cria a organização e convida a equipe.
- **1 pessoa de AppSec ou tech lead:** cadastra sistemas e políticas e conecta o repositório.
- **Quem cuida da CI do repositório:** cola o workflow e o segredo (10 minutos).
- **1 ou 2 desenvolvedores:** conferem o que enxergam.
- **Nós:** suporte, consultor de AppSec e operação.

## Duração

10 dias úteis.

- **Dia 1:** reunião de abertura (45 min) e acesso liberado.
- **Dias 2 a 8:** o cliente executa os passos abaixo.
- **Dia 5:** conversa rápida de acompanhamento (20 min).
- **Dias 9 e 10:** reunião de encerramento e decisão.

## Passo a passo do cliente

Cada passo leva de 10 a 30 minutos. A Central de ajuda, dentro do produto, explica cada tela.

### 1. Entrar e criar a organização
- O Administrador entra pelo link recebido, ativa o MFA e cria a organização.
- **Confira:** a tela de Primeiros passos aparece e mostra o que falta.

### 2. Convidar a equipe
- Convide pelo menos 1 AppSec e 1 Desenvolvedor. Opcional: Auditor.
- **Confira:** o convite só funciona com o e-mail convidado e expira em 7 dias.

### 3. Cadastrar sistemas
- Cadastre de 3 a 10 sistemas reais (ex.: "Checkout", "App mobile", "Backoffice").
- Preencha criticidade, classificação de dados e responsáveis.
- Pode usar apelidos se o nome real for sensível.
- **Confira:** "Sistemas sem classificação" na Visão geral abre a lista certa.

### 4. Montar o inventário
- Cadastre os repositórios, APIs e componentes de monorepo e ligue cada um ao seu sistema.
- Um mesmo ativo pode pertencer a mais de um sistema.
- **Confira:** o resumo conta ativo compartilhado uma vez só e destaca ativos sem sistema.

### 5. Definir políticas
- Aplique o template recomendado na organização.
- Mude a política de um sistema crítico, por exemplo só Critical em `main`.
- **Confira:** o detalhe do sistema mostra a política efetiva e a origem dela. O histórico guarda cada versão.

### 6. Conectar o repositório à análise de código
- Em Análise de código, escolha o repositório (o mesmo do passo 4), confirme a branch padrão e gere o token.
- Crie o segredo `ACP_INGEST_TOKEN` no repositório e cole o workflow mostrado na tela. Faça push na branch padrão.
- Sem mexer na CI ainda? Use **Enviar arquivo SARIF** com um relatório gerado na sua máquina.
- **Confira:** a tela mostra "1 de 1 em uso" e a análise recebida; o repositório aparece como "Monitorado" no Inventário.

### 7. Tratar as vulnerabilidades
- Em Vulnerabilidades, filtre por severidade e abra as Críticas e Altas.
- Corrija uma de verdade e faça push. Marque outra como falso positivo ou risco aceito, com motivo.
- **Confira:** a corrigida some das abertas sozinha na próxima análise; a triagem guarda nome, data e motivo; o detalhe do sistema mostra as vulnerabilidades dos repositórios dele.

### 8. Testar o escopo do desenvolvedor
- Atribua um sistema ao Desenvolvedor.
- Ele entra e usa a busca (Ctrl+K).
- **Confira:** ele só vê os sistemas atribuídos (e as vulnerabilidades dos repositórios deles) e não consegue editar nada administrativo nem fazer triagem.

### 9. Dar acesso ao consultor
- O Administrador concede acesso ao nosso consultor em Administração > Consultores externos, com prazo de 7 dias.
- Depois, revoga.
- **Confira:** o aviso de acesso aparece enquanto o consultor está dentro, e a revogação corta na hora.

### 10. Conferir a auditoria
- O Administrador ou Auditor abre Evidências e auditoria.
- **Confira:** cada convite, mudança de papel, política, conexão de repositório, análise recebida, triagem e acesso do consultor está registrado com autor e data.

## Critérios de sucesso

A POC passa se o patrocinador responder **sim** a pelo menos 7 dos 10 itens, incluindo obrigatoriamente os itens 1, 2 e 9.

1. Nenhum usuário viu dado de outro cliente nem de sistema fora do seu escopo.
2. Login com MFA funcionou para toda a equipe.
3. A equipe cadastrou sistemas e ativos reais sem precisar da nossa ajuda para a maioria dos passos.
4. O inventário reflete como a empresa enxerga as próprias aplicações.
5. As políticas definidas são as que a empresa gostaria de aplicar.
6. A auditoria responde "quem fez o quê e quando" sem planilha à parte.
7. O acesso do consultor ficou claro e sob controle do cliente.
8. A interface é clara em português, no computador e no celular.
9. A análise encontrou vulnerabilidades reais e relevantes no repositório, sem o código sair da CI.
10. A equipe conseguiu priorizar, corrigir e fazer triagem sem planilha à parte.

Também anotamos, sem peso na decisão: tempo até o primeiro sistema cadastrado, tempo até a primeira análise recebida, falsos positivos por scanner, número de pedidos de suporte e o que faltou para o cliente usar no dia a dia.

## Limitações conhecidas

Conte isso ao cliente na reunião de abertura.

- Análise de código de **1 repositório**, pela CI do cliente. Sem integração direta com GitHub ou GitLab, sem comentário em pull request e sem bloqueio de merge.
- Só a branch padrão abre e fecha vulnerabilidades. Análises de pull request ficam para depois.
- O resultado vem da CI do cliente e não é atestado por nós.
- Sem integração com Jira. Sistemas e ativos são cadastrados à mão.
- Sem importação em massa. Para mais de 10 sistemas, cadastre só uma amostra.
- Sem exclusão de organização pelo próprio cliente. A exclusão no fim é feita por nós.
- Sem relatórios exportáveis, métricas, cobrança ou notificações por e-mail.
- Leitores de tela não foram testados com pessoas.
- Ambiente de POC com suporte em horário comercial, sem SLA.

## Antes de convidar o cliente (checklist nosso)

Vem dos riscos de `docs/FECHAMENTO-v0.3.md`. Não abra a POC sem estes itens.

- [ ] Hospedagem definida, com TLS.
- [ ] IdP real escolhido e login com MFA testado (o claim `amr` precisa chegar).
- [ ] Rate limiting no proxy reverso.
- [ ] Senhas e segredos fora do repositório; credenciais do migrator fora da máquina da aplicação.
- [ ] Backup diário cifrado fora da máquina e um restore de teste nesse ambiente.
- [ ] Canal de incidentes combinado com o cliente (nome, e-mail e telefone dos dois lados).
- [ ] Repositório da POC escolhido pelo cliente e CI dele com saída HTTPS para o domínio da plataforma.
- [ ] Envio de SARIF testado no ambiente da POC (envio manual na tela e um `curl` com token).
- [ ] Termo da POC assinado (`docs/poc/TERMO-POC.md`).
