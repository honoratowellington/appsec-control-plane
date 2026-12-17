# ADR-0015 Sessões, CSRF e contexto do banco
**Estado:** Aceita (M1). **Data:** 2026-12-15.

## Decisão
- Sessão opaca de 256 bits em cookie `acp_session` (com HTTPS: `__Host-acp_session`) (`HttpOnly`, `SameSite=Lax`, `Secure` com HTTPS). Só o SHA-256 é persistido (`user_session`), com expiração (8h) e revogação no logout.
- CSRF: token aleatório por sessão em cookie legível `acp_csrf` (com HTTPS: `__Host-acp_csrf`; `SameSite=Strict`); mutações exigem o cabeçalho `X-CSRF-Token` igual ao hash guardado, e `Origin` exata em allowlist.
- OIDC: Authorization Code + PKCE S256 no backend; `state` de uso único com TTL de 10 min (`oidc_login`, só o hash como chave); `nonce`, `iss`, `aud`, `azp`, `exp` verificados; algoritmos RS256/PS256/ES256; `next` só aceita caminhos relativos.
- MFA: exigida por organização (padrão ligado) pela presença de valores de `amr` reconhecidos.
- Banco: cada consulta roda numa transação com contexto `app.*` (organização, usuário, hash de sessão/estado/convite) derivado do servidor. Políticas RLS liberam apenas linhas correspondentes. Acesso a organização sem membership ativa responde 404.
- Convites: token aleatório exibido uma vez, guardado como hash, uso único, 7 dias, vinculado ao e-mail **verificado** do convidado; o token viaja no fragmento da URL para não aparecer em logs.

## Consequências
Revogar membership corta o acesso na próxima requisição. Sessões não são invalidadas ao remover alguém de uma organização (a pessoa pode pertencer a outras). Rate limiting por IP em memória desde 2026-12-16 (`acp/rate_limit.py`: 30/min em login, callback e aceite de convite; 600/min no restante; exige `--proxy-headers` atrás de proxy). Pendentes: contadores compartilhados para várias réplicas, MFA step-up para ações sensíveis, envio de convite por e-mail, desativação global de conta pela plataforma.

**Atualização (2026-12-17):** com HTTPS os cookies levam o prefixo `__Host-`, aprovado pelo responsável do produto. O navegador só aceita esses cookies com `Secure`, `Path=/` e sem `Domain`, então um subdomínio vizinho não consegue plantar nem sobrescrever a sessão (cookie tossing). Em HTTP local os nomes continuam sem prefixo. Na troca, quem estava logado entra de novo uma vez.
