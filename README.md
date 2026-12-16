# Intercambio

App web en tiempo real para sortear un intercambio de regalos.

## Requisitos

- Python 3.11+ (probado con 3.14 de Homebrew)

## Ejecutar

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python server.py
```

Abrir http://localhost:8000 (puerto configurable con `PORT`).

## Cómo funciona

- Cada visitante escribe su nombre y se une al sorteo vía WebSocket.
- Los nombres son únicos (validado en el servidor, sin distinción de
  mayúsculas/minúsculas ni espacios extra).
- Con 2+ participantes el servidor genera un sorteo aleatorio
  (`secrets`-grade) donde nadie se asigna a sí mismo y cada persona da y
  recibe exactamente un regalo.
- Al hacer clic en tu nombre se revela a quién le darás tu regalo. Las
  asignaciones ajenas nunca se envían al cliente.
- El estado persiste en `state.json` y sobrevive reinicios del servidor y
  recargas de página (la identidad del visitante se guarda en
  `sessionStorage`).

## Estructura

```
server.py               # punto de entrada (aiohttp: HTTP + WS)
exchange/
  models.py             # Participant, ExchangeState
  assignment.py         # derangement aleatorio
  repository.py         # persistencia JSON atómica
  store.py              # reglas de dominio + pub/sub
  gateway.py            # protocolo WebSocket
static/                 # frontend (HTML/CSS/JS)
state.json              # estado persistido (se crea solo)
```
