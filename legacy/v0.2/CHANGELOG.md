# Changelog

## 0.2.0 — local hardening
- Redesign do console, filtros, paginação, exportação, UX de token.
- Gate não atestado retorna UNVERIFIED; remoção de autorização implícita de merge.
- Tokens CI vinculados a projeto, hash e rotação; validação de SHA.
- Validação estrutural, limites, origin/host e headers; dedup corrigida.
- Testes unitários/API/CLI, QA offline Chromium e roteiro E2E.
- Breaking changes: tokens tenant-level invalidados, Origin obrigatória em mutações admin, body 2 MB, CLI exit 2 em PASS não atestado. Migração completa não testada; use novo banco para avaliação.
