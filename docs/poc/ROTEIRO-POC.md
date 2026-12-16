# Roteiro da POC — AppSec Control Plane v0.3

Versão 1, 16/12/2026. Documento para o cliente e para nós. Escrito para ler no celular.

## O que é esta POC

Duas semanas para o cliente organizar as aplicações dele na plataforma e dizer se a base serve: equipe, papéis, inventário de sistemas e políticas de segurança.

**O que a v0.3 ainda não faz:** não analisa código, não conecta ao GitHub ou GitLab, não roda scanner e não bloqueia merge. As políticas ficam em modo monitor. Por isso a POC **não pede acesso ao código-fonte** do cliente. Ela avalia a fundação sobre a qual a análise vai rodar nas próximas versões.

## Quem participa

- **Patrocinador do cliente:** decide no fim se a POC passou.
- **Administrador do cliente:** cria a organização e convida a equipe.
- **1 pessoa de AppSec ou tech lead:** cadastra sistemas e políticas.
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

### 6. Testar o escopo do desenvolvedor
- Atribua um sistema ao Desenvolvedor.
- Ele entra e usa a busca (Ctrl+K).
- **Confira:** ele só vê os sistemas atribuídos e não consegue editar nada administrativo.

### 7. Dar acesso ao consultor
- O Administrador concede acesso ao nosso consultor em Administração > Consultores externos, com prazo de 7 dias.
- Depois, revoga.
- **Confira:** o aviso de acesso aparece enquanto o consultor está dentro, e a revogação corta na hora.

### 8. Conferir a auditoria
- O Administrador ou Auditor abre Evidências e auditoria.
- **Confira:** cada convite, mudança de papel, política e acesso do consultor está registrado com autor e data.

## Critérios de sucesso

A POC passa se o patrocinador responder **sim** a pelo menos 6 dos 8 itens, incluindo obrigatoriamente os itens 1 e 2.

1. Nenhum usuário viu dado de outro cliente nem de sistema fora do seu escopo.
2. Login com MFA funcionou para toda a equipe.
3. A equipe cadastrou sistemas e ativos reais sem precisar da nossa ajuda para a maioria dos passos.
4. O inventário reflete como a empresa enxerga as próprias aplicações.
5. As políticas definidas são as que a empresa gostaria de aplicar quando a análise de código existir.
6. A auditoria responde "quem fez o quê e quando" sem planilha à parte.
7. O acesso do consultor ficou claro e sob controle do cliente.
8. A interface é clara em português, no computador e no celular.

Também anotamos, sem peso na decisão: tempo até o primeiro sistema cadastrado, número de pedidos de suporte e o que faltou para o cliente usar no dia a dia.

## Limitações conhecidas

Conte isso ao cliente na reunião de abertura.

- Sem análise de código, scanners, achados ou bloqueio de merge. Isso vem nas próximas versões.
- Sem integração com GitHub, GitLab, Jira ou CI. Tudo é cadastrado à mão.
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
- [ ] Termo da POC assinado (`docs/poc/TERMO-POC.md`).
