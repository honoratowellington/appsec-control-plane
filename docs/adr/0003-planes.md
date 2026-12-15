# ADR-0003 Planos de controle, execução e inteligência
**Estado:** Aceita.

Control plane (API, autorização, política, dados) é determinístico e o único com autoridade de decisão. Execution plane (workers de análise) roda isolado, read-only, sem segredos amplos e sem autoridade de gate. Intelligence plane (IA opcional) apenas sugere; nunca aprova, mescla, faz deploy nem decide gate/bypass.
