# ADR-0011 Keycloak local como IdP de desenvolvimento
**Estado:** Aceita para v0.3. **Data:** 2026-12-15.

## Contexto
ADR-0002 exige OIDC gerenciado, mas não há IdP contratado e o desenvolvimento roda no Windows com Docker Desktop.

## Decisão
Usar Keycloak (Apache-2.0) em container apenas para desenvolvimento e testes, com realm importado de arquivo (usuários sintéticos, TOTP disponível). A API depende só de OIDC padrão (discovery, JWKS, `iss`, `aud`, `nonce`, PKCE), sem APIs proprietárias do Keycloak.

## Consequências
Trocar de IdP em produção é configuração. Keycloak local não é endurecido e não deve ser exposto fora de loopback.
