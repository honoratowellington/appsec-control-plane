# Termo de prova de conceito (POC)

Modelo simples, versão 2, 16/12/2026 (inclui análise de código). **Não é parecer jurídico.** Peça a um advogado para revisar antes do primeiro uso.

**Fornecedor:** [nome e CNPJ]
**Cliente:** [nome e CNPJ]
**Responsáveis:** [nome e e-mail de cada lado]

## 1. Objeto
O Cliente avalia o AppSec Control Plane em ambiente de testes, com acesso a todas as funcionalidades e análise de código limitada a **1 (um) repositório**, conforme o Roteiro da POC anexo.

## 2. Prazo
De [data] a [data], 10 dias úteis. Pode ser prorrogado uma vez, por e-mail, por até 10 dias úteis.

## 3. Custo
Sem custo para o Cliente. Não há compromisso de compra de nenhuma das partes.

## 4. Natureza do produto
O produto está em fase de testes e é fornecido "no estado em que se encontra", sem SLA nem garantia de disponibilidade. As limitações conhecidas estão no Roteiro. A plataforma **não recebe nem guarda código-fonte**: os scanners rodam na CI do Cliente, que envia só o relatório dos resultados.

## 5. Dados que o Cliente insere
- O Cliente cadastra metadados: nomes de sistemas, repositórios e componentes, criticidade, classificação de dados e e-mails da equipe.
- A CI do repositório escolhido envia relatórios dos scanners (SARIF). A plataforma guarda só os dados da vulnerabilidade: regra, severidade, arquivo e linha, pacote e versão, descrição da regra e histórico. **Não guarda trechos de código, o valor de segredos encontrados nem o relatório original.**
- Nomes de arquivos e de pacotes revelam parte da estrutura do código. O Cliente escolhe o repositório e pode desconectá-lo a qualquer momento.
- O token de envio é do Cliente, só serve para enviar resultados e pode ser trocado ou revogado por ele. O Fornecedor guarda apenas um hash dele.
- O Cliente **não deve** inserir código-fonte, senhas, chaves, tokens nem dados pessoais de clientes dele em campos de texto. Nomes de sistemas podem ser apelidos.
- O Fornecedor usa esses dados só para a POC. Não vende, não compartilha e não usa para treinar modelos. Vulnerabilidades são informação confidencial do Cliente (item 6).
- Os e-mails da equipe são dados pessoais. O Fornecedor os trata como operador, conforme a LGPD, só para dar acesso à plataforma.

## 6. Confidencialidade
- Cada parte mantém em sigilo o que receber da outra: dados do Cliente, de um lado, e produto, telas, documentação e preços do Fornecedor, do outro.
- O sigilo vale durante a POC e por 2 anos depois dela.
- Não é sigilosa a informação que já era pública, que a parte já tinha ou que precisa ser revelada por lei.

## 7. Segurança e incidentes
- O Fornecedor protege o ambiente com MFA, isolamento entre clientes, auditoria e backup cifrado.
- Em caso de incidente que afete os dados do Cliente, o Fornecedor avisa pelo canal combinado em até 48 horas da confirmação.

## 8. Fim da POC
- Até 15 dias após o fim, o Fornecedor exclui a organização do Cliente e os dados dela, inclusive vulnerabilidades e histórico de análises, e confirma por e-mail.
- O Cliente remove o workflow e o segredo da CI dele; o token é revogado pelo Fornecedor no encerramento.
- Cópias de backup são apagadas no ciclo normal de rotação, em até [30] dias.
- Se as partes assinarem contrato antes disso, o Cliente pode pedir para manter os dados.

## 9. Feedback
O Fornecedor pode usar as opiniões e sugestões do Cliente para melhorar o produto, sem citar o nome do Cliente sem autorização por escrito.

## 10. Foro
[Cidade], [UF].

Assinaturas:

______________________ Fornecedor   Data: __/__/____

______________________ Cliente   Data: __/__/____
