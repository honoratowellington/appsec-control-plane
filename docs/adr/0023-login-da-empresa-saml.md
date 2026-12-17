# ADR-0023 Login da empresa (SAML) pelo Keycloak
**Estado:** Aceita. **Data:** 2026-12-17.

## Contexto
Clientes maiores querem entrar com a conta da empresa (Entra ID, Okta, Google Workspace, ADFS), que quase sempre fala SAML. A API só fala OIDC com o Keycloak (ADR-0002) e confia no claim `amr` para MFA. Um IdP de cliente é uma fonte externa: não pode assinar e-mails de outra empresa, nem servir de MFA para organizações que não são dele.

## Decisão
- **Keycloak faz a ponte.** Cada cliente vira um provedor de identidade SAML no realm `acp`, criado pelo operador com `deploy/keycloak/add-saml-idp.sh <alias> <metadata>`. Asserções assinadas, NameID e-mail, binding POST. O provedor fica escondido do formulário (`hideOnLogin`): só se chega a ele pelo `kc_idp_hint`. A API continua só com OIDC.
- **`idp` no ID token.** Um mapper de nota de sessão (`identity_provider`) põe no token o alias que intermediou o login. A sessão guarda esse valor (`user_session.idp`).
- **Uma organização, um provedor, seus domínios** (`org_sso`, migração 0012). O operador liga o alias à organização pela CLI (`python -m acp.cli sso set`), com os domínios de e-mail permitidos. Um domínio pertence a uma só organização. Só o migrator escreve; os membros leem a linha da própria organização.
- **Entrada.** "Entrar com o login da empresa" pede o e-mail; `/auth/login?sso=` acha o alias pelo domínio e manda o `kc_idp_hint`. Domínio sem SSO volta com `login_error=sso_unknown` (dá para descobrir quais domínios têm SSO, como em qualquer SaaS).
- **Domínio conferido no retorno.** Se o token traz `idp`, o e-mail tem de ser de um dos domínios daquele alias; senão o login é recusado (`sso_domain`) e nenhuma sessão é criada. Isso impede um IdP de cliente de aceitar convites ou entrar como e-mail de outra empresa.
- **Obrigatório** (`required`): membros só entram na organização com uma sessão daquele provedor (`403 sso_required`). Serve para o cliente desligar alguém no IdP dele e ter efeito aqui no próximo login.
- **MFA do provedor** (`idp_mfa`): só quando o contrato diz que o IdP do cliente exige MFA. Aí um login por aquele provedor conta como MFA **só naquela organização**. Owner e consultores continuam precisando do TOTP do Keycloak.
- **TOTP só para login com senha.** O realm passa a usar o fluxo `acp browser` (cookie, redirecionador de IdP, senha + OTP obrigatórios). O cadastro do TOTP vem desse passo e não mais de uma ação padrão para toda conta nova, que obrigava quem vem pelo SAML a cadastrar um autenticador inútil (visto no ensaio com Keycloak 26.8).

## Consequências
- Login SAML iniciado pelo IdP (o usuário clica no app no portal da empresa) não é suportado: a entrada começa pelo nosso botão.
- Se o cliente mudar o certificado, rodar o script de novo com o mesmo alias atualiza o provedor a partir do metadata.
- Desligar alguém no IdP do cliente não derruba a sessão já aberta aqui (até 8 horas). Para corte imediato, o Administrador remove o membro ou o operador usa `sessions revoke`.
- Contas criadas pelo SAML ficam no Keycloak; ao excluir a organização, apague-as lá também (runbook).
- O primeiro login com senha (cadastro do TOTP) continua chegando sem `amr` de MFA; a pessoa entra de novo para o MFA contar.
