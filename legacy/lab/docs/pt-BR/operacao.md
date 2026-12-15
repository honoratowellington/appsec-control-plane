# Guia de operação — laboratório Juice Shop

Versão do produto: v0.2.0. Somente ambiente local e dados públicos de laboratório. Não há DAST integrado, GitHub App, RBAC individual, cobrança ou benchmark real. O adaptador não comprova execução, cobertura, aplicabilidade ou explorabilidade.

## Instalação (Windows PowerShell)

Pré-requisitos: Python 3.11+, Docker Desktop em execução, Git. Extraia o ZIP da plataforma e este kit em pastas separadas.

No diretório `appsec-platform`:

```powershell
python -m app.setup_local
python -m app.setup_local --serve
```

Acesse http://127.0.0.1:8080. Usuário `demo`, senha gerada e mantida em `.env`. Nunca compartilhe credenciais. Crie o projeto `OWASP Juice Shop`, limite CRITICAL, e importe `examples/block.json` como demonstração sintética.

Em outro terminal:

```powershell
docker pull bkimminich/juice-shop
docker run -d --name juice-shop -p 127.0.0.1:3000:3000 bkimminich/juice-shop
docker ps
```

Acesse http://127.0.0.1:3000. Nunca exponha o laboratório à internet.

## SCA real de código público

No diretório raiz deste kit, execute os comandos abaixo. Não é necessário instalar dependências ou executar código do repositório. Para laboratório, as imagens usam as tags padrão; registre os digests e use versões verificadas e fixadas em produção.

```powershell
git clone --depth 1 https://github.com/juice-shop/juice-shop.git
$src = (Resolve-Path .\juice-shop).Path
$revision = git -C $src rev-parse HEAD
New-Item -ItemType Directory -Force .\reports | Out-Null
$out = (Resolve-Path .\reports).Path
docker run --rm --mount "type=bind,source=$src,target=/src,readonly" --mount "type=bind,source=$out,target=/out" aquasec/trivy fs --scanners vuln --format json --output /out/juice-shop-sca.json /src
if ($LASTEXITCODE -ne 0) { throw 'Trivy falhou; nao importe o resultado' }
python .\make_sca_bundle.py .\reports\juice-shop-sca.json .\reports\juice-shop-bundle.json --revision $revision
```

Importe `reports/juice-shop-bundle.json` na plataforma, selecionando o projeto correto. A revisão identifica o código clonado, que não necessariamente corresponde à imagem Docker em execução. A avaliação é apenas SCA; não se deve marcar SAST, IaC ou Secrets como concluídos. Um BLOCK por cobertura incompleta é esperado. Se o adaptador recusar o tamanho, não trunque os resultados: a ingestão de grandes relatórios é uma lacuna do produto. O banco de vulnerabilidades do Trivy pode variar com a data.

## Critérios de observação

- Login, criação de projeto, busca, filtros, paginação e auditoria.
- Diferença entre evidência sintética e avaliação externa de dependências.
- Correção disponível, CVE, severidade, módulo e decisão indicativa.
- Erros compreensíveis, clareza do onboarding e ausência de autorização de merge.
- Nenhuma alegação de exploração ou cobertura DAST.

Encerramento: Ctrl+C no terminal da plataforma; `docker stop juice-shop` e `docker rm juice-shop` para o laboratório. Preserve relatórios de teste e não publique `.env`.

## Manual futuro por papel

Admin do cliente: conectar provedores, convidar usuários, políticas, faturamento e auditoria. AppSec: triagem, evidências, SLAs e exceções conforme autorização. Dev: findings atribuídos, recomendações, chamados e solicitações de reteste. Proprietário do SaaS: operação comercial e saúde do serviço, sem acesso implícito ao código do cliente. Documentar cada ação em PT-BR e EN-US, com pré-requisitos, permissões, passos, resultados, falhas e reversão.

Referências: https://github.com/juice-shop/juice-shop ; https://github.com/aquasecurity/trivy
