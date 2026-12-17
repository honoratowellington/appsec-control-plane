# Login da empresa (SAML)

Para um cliente entrar com a conta corporativa (Entra ID, Okta, Google Workspace, ADFS). O Keycloak recebe o SAML do cliente e a aplicação continua falando OIDC com o Keycloak (ADR-0023). Leva uns 20 minutos, metade do lado do cliente.

Antes: a organização já existe na plataforma (o Administrador do cliente criou) e você tem o UUID dela (`python -m acp.cli org list`). Os comandos abaixo rodam na VPS, em `/opt/acp`:

```bash
acp() { docker compose -f deploy/compose.yaml --env-file deploy/.env "$@"; }
```

## 1. Escolher o alias e mandar os dados para o cliente

O alias identifica o cliente nas URLs: letras minúsculas, números e hífen, por exemplo `acme-saml`. O que o cliente cadastra no IdP dele (aplicação SAML "não galeria" no Entra ID, "SAML 2.0 app" no Okta):

| Campo | Valor |
|---|---|
| Identificador (Entity ID) | `https://auth.sast.honorato-cyber.com.br/realms/acp` |
| URL de resposta (ACS), POST | `https://auth.sast.honorato-cyber.com.br/realms/acp/broker/<alias>/endpoint` |
| Metadata do nosso lado | `https://auth.sast.honorato-cyber.com.br/realms/acp/broker/<alias>/endpoint/descriptor` (funciona depois do passo 2) |
| NameID | endereço de e-mail |
| Atributos | e-mail, nome, sobrenome |
| Assinatura | assinar a asserção (ou resposta e asserção) |

Peça de volta a **URL do metadata de federação** do IdP deles (no Entra ID: "URL de Metadados de Federação do Aplicativo"), os **domínios de e-mail** da empresa e se o IdP **exige MFA** para todos (por escrito, vai no contrato).

## 2. Criar o provedor no Keycloak

Okta e Google usam nomes simples de atributo (`email`, `firstName`, `lastName`), que são o padrão. Para Entra ID ou ADFS, passe os nomes longos:

```bash
acp exec -e SAML_EMAIL_ATTR=http://schemas.xmlsoap.org/ws/2005/05/identity/claims/emailaddress \
  -e SAML_FIRST_ATTR=http://schemas.xmlsoap.org/ws/2005/05/identity/claims/givenname \
  -e SAML_LAST_ATTR=http://schemas.xmlsoap.org/ws/2005/05/identity/claims/surname \
  idp bash /opt/keycloak/data/import/add-saml-idp.sh acme-saml \
  "https://login.microsoftonline.com/<tenant>/federationmetadata/2007-06/federationmetadata.xml?appid=<app>" \
  "Acme"
```

O script lê o metadata (URL do SSO, certificados), exige asserções assinadas, esconde o provedor do formulário de login e cria os mapeamentos de e-mail e nome. Rodar de novo com o mesmo alias atualiza tudo, por exemplo quando o cliente troca o certificado.

Se o realm foi criado antes desta versão, rode também `configure-realm.sh` uma vez (adiciona o claim `idp` e o fluxo de login novo).

## 3. Ligar o provedor à organização

```bash
acp run --rm --no-deps -T migrate python -m acp.cli sso set \
  --org-id <uuid> --alias acme-saml --domains acme.com.br,acme.com \
  --reason "Contrato Enterprise: login da empresa" [--idp-mfa] [--required]
```

- `--domains`: só e-mails desses domínios entram por esse provedor. Um domínio só pode ser de uma organização.
- `--idp-mfa`: só se o cliente confirmou por escrito que o IdP exige MFA. Sem isso, quem entra pelo SAML numa organização que exige MFA é bloqueado.
- `--required`: depois que todos já entraram pelo SAML ao menos uma vez, obrigue o login da empresa. Quem entrar com senha recebe "Esta organização exige o login da empresa".

Conferir: `... python -m acp.cli sso show --org-id <uuid>`. Desfazer: `sso clear --org-id <uuid> --reason "..."`. Tudo vai para a auditoria da plataforma e da organização (`org.sso_set`, `org.sso_clear`); o Administrador vê o estado em Administração > Segurança.

## 4. Testar com o cliente

1. Na tela de entrada, "Entrar com o login da empresa (SSO)", e-mail corporativo, Continuar.
2. Deve ir direto para a tela de login da empresa e voltar logado.
3. Na primeira vez, se já existir uma conta com o mesmo e-mail no Keycloak (alguém que entrou com senha antes), o Keycloak pede a senha antiga para ligar as duas contas. Depois disso a pessoa usa só o SAML.
4. Convites: o Administrador convida pelo e-mail corporativo, como sempre. A pessoa aceita depois de entrar pelo SAML.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| "Não há login da empresa configurado para este e-mail" | Domínio fora do `--domains` ou passo 3 não feito |
| "O login da empresa não pode ser usado com este e-mail" | O IdP mandou um e-mail de outro domínio (atributo de e-mail errado, ou conta de convidado) |
| Erro do Keycloak "Invalid signature" | Certificado trocado: rode o passo 2 de novo |
| "Esta organização exige segundo fator" logo após o SAML | Falta `--idp-mfa` (se o IdP exige MFA) ou a organização não deveria exigir MFA |
| Página "Mobile Authenticator Setup" depois do SAML | Realm antigo: rode `configure-realm.sh` |

Ensaio de 2026-12-17: Keycloak 26.8.2 com um segundo realm fazendo papel de IdP SAML do cliente. Login pelo SAML sem pedir TOTP, `idp` na sessão, e-mail de outro domínio recusado, `--idp-mfa` e `--required` valendo, login com senha pedindo cadastro do TOTP e `amr` com `pwd` e `otp` no login seguinte.
