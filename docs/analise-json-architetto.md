# Análise do JSON exportado pelo Architetto

Arquivo analisado: `manutencao-preventiva-api-draft.json` (rascunho do Solution Studio, `saved_at` 2026-10-23T23:21:53Z, `app_type: Architect`).

Contexto: a geração de código pelo Architetto não foi liberada pela empresa parceira durante o semestre. A única saída da ferramenta disponível é este JSON, que reúne as entradas preenchidas pelo grupo, a estruturação em domínios, campos e endpoints e valores padrão da própria ferramenta. Esta API foi implementada por um assistente de IA (Claude, Anthropic) tendo esse JSON como especificação de entrada. O JSON foi comparado com o artigo (Quadros 3 a 9) e com o próprio `moduleNotes.service_definition`.

O arquivo não permite separar, item a item, o que foi digitado pelo grupo do que foi derivado ou preenchido por padrão pela ferramenta. A atribuição de cada achado deve ser confirmada pelo grupo.

## 1. Achados (22)

### A. Contrato de endpoints (4)

| ID | Achado | Evidência no JSON |
|----|--------|-------------------|
| A1 | Endpoint de situação (RF05) registrado com o caminho errado e duplicando outro | `domains[0].endpoints[4]`: `GET /maquinas/{id}`, rota real só no `summary` ("rota /maquinas/{id}/situacao") |
| A2 | Consulta de usos com caminho plano | `domains[1].endpoints[1]`: `GET /usos`; rota real `/maquinas/{id}/usos` só no texto |
| A3 | Consulta de manutenções com caminho plano | `domains[2].endpoints[1]`: `GET /manutencoes`; rota real `/maquinas/{id}/manutencoes` só no texto |
| A4 | Filtro do RF06 sem parâmetro estruturado | `GET /maquinas`; `situacao=pendente` aparece apenas no `summary` |

Resultado: 5 dos 9 endpoints (56%) estão estruturalmente corretos; 4 (44%) só podem ser implementados lendo o texto livre.

### B. Modelo de dados (6)

| ID | Achado |
|----|--------|
| B1 | `codigo` não tem marcação de unicidade; RN01 existe apenas como texto |
| B2 | `tipo` é `enum` sem valores (preventiva/corretiva aparecem só na descrição do domínio) |
| B3 | Nenhum campo tem faixa, tamanho ou formato (coerente com os achados M-1 e M-2 do teste exploratório) |
| B4 | `id`, `data_cadastro` e `horas_acumuladas` estão como `required`, sem distinção entre entrada e saída: um cliente teria de enviar o próprio `id` |
| B5 | `maquina_id` é um `uuid` solto, sem relação declarada com `maquinas` |
| B6 | Não há campo de proprietário, setor autorizado ou perfil. O plano de testes exige "acesso a recursos de outro usuário" (BOLA), mas o modelo não oferece base para essa regra |

### C. Regras de negócio (2)

| ID | Achado |
|----|--------|
| C1 | RN03 foi repartida entre os domínios `usos` e `manutencoes`. A regra vale para "o último registro da mesma máquina", qualquer que seja o tipo; separada, perde a semântica entre entidades |
| C2 | Casos em aberto listados no DAS (referência antes da 1ª manutenção, empate de datas, efeito da corretiva, concorrência) não foram sinalizados nem resolvidos |

### D. Coerência de configuração (10)

| ID | Achado | Evidência |
|----|--------|-----------|
| D1 | Banco em memória contradiz os testes de integração "com banco de dados" e o "banco temporário" do pipeline | `databaseType: in-memory` × `moduleNotes.quality_assurance` / `devsecops` |
| D2 | Migração e backup habilitados sem banco persistente | `migrationTool: none`, `cdItems.db_migration_automation: true`, `backup_before_release: true` |
| D3 | Deploy em Kubernetes sem IaC nem alvo de cluster | `deploy_tool: Kubernetes`, `createIac: false`, `moduleNotes.iac: ""` |
| D4 | `iacConfig` preenchido com dados de outro projeto | `project_name: orders-platform`, "gestão de pedidos", AWS/EKS, `payment-gateway, anti-fraud`, SQS, ERP `korp`, `blue-green` |
| D5 | Telas de frontend com o menu da própria ferramenta, embora não haja frontend | `createFrontend: false`, mas `frontendScreens` com Login/Home e itens "Criar Solução", "Soluções", "Health Inspector" |
| D6 | Integração vazia aceita | `integrations: [{"name": "", "type": ""}]` |
| D7 | Dois limiares de cobertura | `minTestCoverage: 70` × `sonar_coverage_gate: 80` |
| D8 | Sonar desligado, mas gates do Sonar ligados | `sonar: false` / `sonar_enabled: false` × `sonar_quality_gate`, `sonar_scan_pr`, `sonar_scan_main: true` |
| D9 | Tracing ligado sem ferramenta de tracing | `obsTracing: true`, `obsTools: [Prometheus, Grafana]`, `moduleNotes.observability: ""` |
| D10 | JWT sem emissor, validade, origem dos usuários ou papéis | `authType: jwt` e nada mais |

## 2. Decisões tomadas na implementação (20)

Cada achado acima exigiu uma decisão manual para que a especificação se tornasse executável.

| ID | Decisão | Achado |
|----|---------|--------|
| I01 | Caminhos e filtro corrigidos conforme `service_definition` e o Quadro 6 | A1–A4 |
| I02 | `tipo` ∈ {`preventiva`, `corretiva`} | B2 |
| I03 | `id` e `data_cadastro` gerados pelo servidor; `horas_acumuladas` opcional no cadastro (horímetro inicial, padrão 0) | B4 |
| I04 | Unicidade do código sem diferenciar maiúsculas e espaços (`tor-001` = `TOR-001`) | B1 |
| I05 | Validações de faixa e formato em todos os campos; campos extras rejeitados | B3 |
| I06 | RN03 aplicada à sequência combinada de usos e manutenções da máquina; mesma data aceita; data futura rejeitada | C1, C2 |
| I07 | Horímetro da manutenção também obedece à RN02 e atualiza as horas acumuladas | C2 |
| I08 | Antes da 1ª manutenção, a referência é o horímetro do cadastro | C2 |
| I09 | Qualquer manutenção, inclusive corretiva, passa a ser a referência (leitura literal da RN04) | C2 |
| I10 | Plano válido: intervalo > 0 e 0 ≤ limite < intervalo; "atrasada" só quando desde > intervalo (no valor exato, "próxima") | C2 |
| I11 | Lock único nas gravações para impedir que lançamentos simultâneos contornem RN02/RN03 | C2 |
| I12 | Autorização por setor: o JWT carrega `setores`; máquina de outro setor responde 404, e cadastro em setor não autorizado, 403 | B6, D10 |
| I13 | `POST /auth/token` com usuários vindos de variável de ambiente (sem provedor de identidade definido); HS256 fixo, `exp`/`iss` obrigatórios | D10 |
| I14 | 405 para PUT/PATCH/DELETE em usos e manutenções (RN06) | — |
| I15 | Esquema de erro único `{erro, mensagem, regra, detalhes}` | — |
| I16 | Persistência em memória mantida, como pedia o JSON; testes de integração usam o repositório em memória e o deploy fica com 1 réplica | D1 |
| I17 | Passos de backup e migração presentes no CD, mas sem efeito, e registrados como tal | D2 |
| I18 | `iacConfig` e `frontendScreens` ignorados; manifests Kubernetes mínimos escritos à mão | D3, D4, D5 |
| I19 | Gate de cobertura de 70% (`minTestCoverage`), já que o Sonar está desligado | D7, D8 |
| I20 | Tracing não implementado; correlação por `X-Request-ID` nos logs JSON | D9 |

## 3. Defeito encontrado pelos próprios testes

Na primeira execução, 3 testes de integração falharam: o endpoint `POST /maquinas/{id}/manutencoes` repassava o campo `data` ao serviço, cujo parâmetro se chamava `data_manutencao` (erro 500). Os testes de unidade não pegaram o problema porque chamam o serviço diretamente. O defeito foi corrigido antes da versão final.
