# Segurança

Repositório privado e proprietário. Não publicar, não expor serviços locais fora de loopback e não usar dados reais de clientes.

- Ambiente local apenas: senhas de desenvolvimento em `db/init/01-roles.sql` e no realm Keycloak existem só para uso local e devem ser substituídas por segredos gerenciados em qualquer outro ambiente.
- Imagens de container estão pinadas por tag; fixar por digest e escanear antes de distribuir.
- Problemas de segurança: abrir issue privada neste repositório ou falar diretamente com o mantenedor.

Riscos residuais conhecidos do M0: sem autenticação ainda (entra no M1), sem rate limiting na API nova, Keycloak em modo `start-dev`.
