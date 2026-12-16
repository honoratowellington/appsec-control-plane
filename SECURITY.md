# Segurança

Repositório privado e proprietário. Não publicar, não expor serviços locais fora de loopback e não usar dados reais de clientes.

- Ambiente local apenas: senhas de desenvolvimento em `db/init/01-roles.sql` e no realm Keycloak existem só para uso local e devem ser substituídas por segredos gerenciados em qualquer outro ambiente.
- Imagens de container estão pinadas por tag; fixar por digest e escanear antes de distribuir.
- Problemas de segurança: abrir issue privada neste repositório ou falar diretamente com o mantenedor.

Riscos residuais atuais da v0.3: `docs/FECHAMENTO-v0.3.md`. Resposta a incidentes: `docs/ops/RUNBOOK-INCIDENTES.md`. Backups contêm dados de todos os clientes: guarde-os cifrados e fora do repositório (`docs/ops/BACKUP-RESTORE.md`).
