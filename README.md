# 🎟️ Sistema de Venda de Ingressos Assíncrono

Plataforma web para venda de ingressos de eventos de grande porte utilizando arquitetura orientada a mensagens e processamento assíncrono com **Django**, **RabbitMQ**, **Celery**, **PostgreSQL** e **Docker**.

## 🏗️ Arquitetura e Fluxo de Mensageria

```mermaid
flowchart LR
    Cliente([Cliente]) -->|1. POST Compra| Django[Django Web]
    Django -->|2. Reserva Atômica| DB[(PostgreSQL)]
    Django -->|3. Publica Tarefa| RMQ{RabbitMQ Broker}
    
    RMQ -->|Fila: pagamentos| WP[Worker Pagamentos]
    WP -->|Aprovado| RMQ
    WP -->|Recusado: Estorna Estoque| DB
    
    RMQ -->|Fila: ingressos| WI[Worker Ingressos]
    WI -->|Gera Ingressos| RMQ
    
    RMQ -->|Fila: notificacoes| WN[Worker Notificações]
    WN -->|Finaliza Compra| DB
```

### Filas e Responsabilidades

| Fila | Worker | Responsabilidade | Tempo Simulado |
| :--- | :--- | :--- | :--- |
| `pagamentos` | `worker_pagamentos` | Simula aprovação/recusa do pagamento e devolve ingressos em caso de recusa. | 5 a 10 segundos |
| `ingressos` | `worker_ingressos` | Gera ingressos únicos (UUID) após aprovação do pagamento. | 3 a 5 segundos |
| `notificacoes` | `worker_notificacoes` | Registra e simula o envio de confirmação ao cliente, concluindo a compra. | Imediato |

## 🛡️ Concorrência e Tolerância a Falhas
* **Concorrência:** `transaction.atomic()` + `select_for_update()` evitam venda acima do estoque.
* **Idempotência:** Verificação de status e flags (`estoque_devolvido`, `get_or_create`) impedem duplicidade.
* **Confiabilidade:** `task_acks_late = True` e `worker_prefetch_multiplier = 1` recuperam tarefas se um worker cair.
* **Retentativas:** Até 3 tentativas automáticas (`max_retries=3`) com intervalo de 5 segundos.

## 📊 Testes de Escalabilidade (50 solicitações)

| Cenário | Workers de Pagamento | Tempo Médio Estimado | Comportamento da Fila |
| :--- | :--- | :--- | :--- |
| Cenário 1 | 1 Worker | ~ 375 segundos | Processamento sequencial; maior acúmulo na fila `pagamentos`. |
| Cenário 2 | 2 Workers | ~ 190 segundos | Redução de ~50% no tempo total com divisão de carga. |
| Cenário 3 | 3 Workers | ~ 125 segundos | Redução de ~66% no tempo total; escoamento rápido do pico. |

## 🚀 Como Executar

```bash
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
```

* **Loja / Compra:** `http://localhost:8000/`
* **Dashboard Admin:** `http://localhost:8000/dashboard/`
* **Django Admin:** `http://localhost:8000/admin/`
* **RabbitMQ Management:** `http://localhost:15672/` (`guest` / `guest`)