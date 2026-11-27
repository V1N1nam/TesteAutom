# API de Manutenção Preventiva

API REST (Python 3.12 + FastAPI) para o controle da manutenção preventiva de equipamentos industriais:
cadastro de máquinas, apontamentos de uso, manutenções e situação de vencimento (em dia, próxima ou atrasada).

Implementada por um assistente de IA (Claude, Anthropic) a partir do JSON exportado pelo Architetto
(`manutencao-preventiva-api-draft.json`), porque a geração de código da ferramenta não foi liberada.
Divergências do JSON e decisões de implementação: [docs/analise-json-architetto.md](docs/analise-json-architetto.md).

## Demonstração rápida (painel web)

Windows: dê dois cliques em `rodar.bat`. Linux/Mac: `./rodar.sh`. Ou, com as dependências instaladas:

```bash
python -m app.demo
```

Abre `http://127.0.0.1:8000/painel` com 8 máquinas fictícias (4 em dia, 2 próximas, 2 atrasadas).
Login: `admin` / `admin123`. Pelo painel dá para filtrar, ver a situação e o histórico, registrar uso e
manutenção e cadastrar máquinas; as regras de negócio (RN02, RN03…) aparecem como mensagens de erro.
Os dados ficam em memória e somem ao fechar.

## Rodar

```bash
pip install -r requirements-dev.txt
uvicorn app.main:app --reload            # APP_ENV=dev por padrão
# Swagger:  http://localhost:8000/docs
# OpenAPI:  http://localhost:8000/openapi.json  (cópia versionada em openapi.json)
```

Token de desenvolvimento:
```bash
curl -s -X POST localhost:8000/auth/token -H 'Content-Type: application/json' \
  -d '{"username":"admin","password":"admin123"}'
```
Usuários de dev: `admin` (todos os setores) e `usinagem` (só o setor Usinagem). Fora de dev/test,
`JWT_SECRET` (mínimo de 32 caracteres) e `API_USERS` são obrigatórios:
`[{"username":"...","senha":"...","setores":["Usinagem"]}]`.

## Endpoints

| Método | Rota | Requisito |
|---|---|---|
| POST | /auth/token | autenticação |
| POST | /maquinas | RF01 |
| GET | /maquinas/{id} | — |
| PUT | /maquinas/{id}/plano | plano (idempotente) |
| GET | /maquinas/{id}/situacao | RF05 |
| GET | /maquinas?situacao=pendente | RF06 (também `em_dia`, `proxima`, `atrasada`) |
| POST / GET | /maquinas/{id}/usos | RF02 / RF04 |
| POST / GET | /maquinas/{id}/manutencoes | RF03 / RF04 |
| PUT/PATCH/DELETE | /maquinas/{id}/{usos,manutencoes}/{rid} | 405 (RN06) |

Códigos: 200, 201, 401, 403 (cadastro em setor sem permissão), 404, 405, 409, 422.

## Testes

```bash
pytest                                  # 74 testes
pytest tests/unit --cov=app --cov-fail-under=70
pytest tests/security                   # OWASP API Top 10: 401, tokens forjados, BOLA
newman run postman/manutencao-preventiva-api.postman_collection.json   # API rodando em :8000
```

| Nível | Pasta | Testes |
|---|---|---|
| Unidade (RN01–RN06, sem HTTP) | tests/unit | 31 |
| Integração (HTTP + repositório; CT01–CT08) | tests/integration | 15 |
| Contrato (OpenAPI 3.1 + schemas das respostas) | tests/contract | 5 |
| Segurança (CT09, JWT, BOLA, XSS) | tests/security | 22 |
| Ponta a ponta (uvicorn real + cliente HTTP) | tests/e2e | 1 |

Se o contrato mudar, rode `python scripts/export_openapi.py`. O teste de contrato falha
quando `openapi.json` fica desatualizado.

## CI/CD

- `.github/workflows/ci.yml`: build → ruff (lint + formatação) + bandit (SAST) + gitleaks (segredos)
  → unidade com gate de 70% → integração/contrato/e2e → segurança + pip-audit → imagem Docker
  + Trivy → quality gate.
- `.github/workflows/cd.yml` + `deploy.yml`: imagem no GHCR → homologação → produção (com aprovação
  manual). Cada deploy faz healthcheck (`rollout status`), roda o smoke test (`scripts/smoke.py`),
  valida as métricas e faz rollback automático em caso de falha.
- O CD só roda com a variável de repositório `DEPLOY_ENABLED=true` (Settings › Secrets and variables › Actions › Variables).
- Secrets necessários por environment: `KUBECONFIG_B64`, `JWT_SECRET`, `API_USERS`, `SMOKE_USER`,
  `SMOKE_PASSWORD`. Configure "Required reviewers" no environment `producao`.

## Limitações conhecidas
- Persistência em memória: os dados se perdem a cada restart, e o serviço roda com 1 réplica.
- Sem provedor de identidade: os usuários vêm de variável de ambiente, com senha em texto.
- Sem tracing distribuído, paginação, versionamento de API ou chave de idempotência no POST.
- Os workflows foram validados com actionlint, mas não rodaram no GitHub Actions; o Dockerfile e
  os manifests não foram executados em um cluster.
