# Referências de mercado para a experiência do produto

Padrões recorrentes em consoles de AppSec e de segurança para desenvolvedores, usados como
referência de **padrão de interação**, nunca de marca, texto ou layout (identidade própria, ADR-0018).
Cada padrão aponta o que já existe aqui e o próximo passo possível.

| Padrão | Por que funciona | No produto hoje | Próximo passo |
|---|---|---|---|
| **Primeiros passos guiados** com progresso real | Reduz o tempo até o primeiro valor; o cliente sabe o que falta | Checklist na Visão geral a partir de dados reais | Destacar a próxima etapa pendente como ação principal |
| **Indicadores clicáveis** ("o número leva à lista filtrada") | Transforma painel em fila de trabalho | Atalhos na Visão geral (sistemas, ativos) | Abrir a lista já filtrada (ex.: só sem classificação, só sem sistema) |
| **Estados vazios que ensinam** | A tela vazia é a primeira impressão de um cliente novo | Sistemas e Inventário explicam e oferecem a 1ª ação | Levar o mesmo padrão a Auditoria e Políticas |
| **Honestidade de capacidade** ("planejado", "monitor") | Em segurança, prometer cobertura inexistente é risco | Capacidades com estado e versão prevista | Selo "modo monitor" visível nas telas de política |
| **Severidade e criticidade por cor + texto** | Leitura rápida sem depender só de cor (WCAG) | Badges de criticidade com rótulo | Legenda curta junto às tabelas |
| **Busca global por teclado** (Ctrl+K) | Navegação rápida para usuários técnicos | Existe (ADR-0018) | Ações rápidas na busca ("Novo sistema") |
| **Feedback imediato após salvar** | Confirma a ação sem trocar de tela | Avisos de sucesso ao criar sistema/ativo | Estender a edição de políticas e convites |
| **Escopo por papel visível** | O desenvolvedor entende por que vê menos | Desenvolvedor vê só sistemas atribuídos | Aviso "você vê só o que foi atribuído a você" nas listas |
| **Modo escuro de primeira classe** | Muito usado por times técnicos | Tema escuro com contraste verificado no CI | — |

## Critérios que valem para qualquer tela nova

1. Primeira dobra responde "o que preciso fazer agora?".
2. Todo número leva a uma lista; toda lista vazia diz o próximo passo.
3. Nada aparece como protegido, monitorado ou corrigido sem fonte real.
4. Axe (WCAG 2.1 AA) claro e escuro, de 390 a 3440 px.
