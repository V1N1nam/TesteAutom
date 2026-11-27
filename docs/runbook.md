# Runbook — manutencao-preventiva-api

## Sinais
- `GET /health/live` (liveness) e `GET /health/ready` (readiness).
- `GET /metrics` (Prometheus): `http_requests_total`, `http_request_duration_seconds`,
  `manutencao_eventos_total`, `manutencao_regras_rejeitadas_total{regra}`.
- Logs JSON no stdout, com `request_id` (cabeçalho `X-Request-ID`).

## Alertas sugeridos (Prometheus/Grafana)
| Alerta | Expressão | Ação |
|---|---|---|
| Taxa de 5xx > 1% por 5 min | `sum(rate(http_requests_total{status=~"5.."}[5m])) / sum(rate(http_requests_total[5m])) > 0.01` | Ver logs pelo `request_id`; se começou após um deploy, fazer rollback |
| p95 > 500 ms por 10 min | `histogram_quantile(0.95, sum by (le) (rate(http_request_duration_seconds_bucket[5m]))) > 0.5` | Ver CPU/memória do pod (`kubectl top pod`) |
| Pico de 401 | `sum(rate(http_requests_total{status="401"}[5m])) > 5` | Possível token expirado em cliente ou tentativa de acesso |

## Rollback
```
kubectl -n manutencao-<ambiente> rollout undo deploy/manutencao-preventiva-api
kubectl -n manutencao-<ambiente> rollout status deploy/manutencao-preventiva-api
```

## Limitação crítica
A persistência é **em memória** (definição do JSON do Architetto). Todo restart, deploy ou
rollback **apaga os dados**, e o serviço não pode ter mais de 1 réplica. Não usar em produção
real antes de trocar o `Repositorio` por um banco persistente.

## Rotação do segredo JWT
Atualize o secret `JWT_SECRET` do environment no GitHub e rode o CD de novo. Os tokens emitidos
antes da troca deixam de valer.
