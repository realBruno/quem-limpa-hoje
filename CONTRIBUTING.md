# Como contribuir

## Branches

| Branch | Para quê | Recebe merge de |
|---|---|---|
| `main` | produção: o que está no ar | `hml` (release) e `hotfix/*` |
| `hml` | homologação: testar antes de publicar | `develop` |
| `develop` | integração do que está pronto | branches de trabalho |

Ninguém faz commit direto em `main`, `hml` ou `develop`: tudo entra por pull request, com o CI passando.

### Branches de trabalho

Saem de `develop` e voltam para `develop` por pull request.

| Prefixo | Quando usar | Exemplo |
|---|---|---|
| `us/` | história de usuário (uma funcionalidade vista por quem usa) | `us/12-lembrete-no-dia` |
| `feat/` | funcionalidade técnica ou parte de uma história | `feat/feed-ical` |
| `fix/` | correção de bug | `fix/logout-sem-efeito` |
| `chore/` | configuração, dependências, CI | `chore/atualiza-fastapi` |
| `docs/` | só documentação | `docs/fluxo-de-branches` |
| `refactor/` | mudança interna sem alterar comportamento | `refactor/separa-servicos` |
| `test/` | só testes | `test/trocas-simultaneas` |
| `hotfix/` | correção urgente em produção: **sai de `main`** | `hotfix/login-quebrado` |

Nomes em minúsculas, com hífen. Se houver issue, comece pelo número: `us/12-...`.

### Caminho de uma mudança

```
feat/x  ──PR──▶  develop  ──PR──▶  hml  ──PR──▶  main
                                                  │
hotfix/y ─────────────PR──────────────────────────┘
          (depois, main é mesclada de volta em hml e develop)
```

## Commits

Mensagens no formato [Conventional Commits](https://www.conventionalcommits.org/pt-br/), em português:

```
fix: membro removido não volta com o código antigo
feat(trocas): pedido aberto para a casa toda
chore: CI com pytest e build do front
```

## Antes de abrir o pull request

```bash
cd backend && pytest
cd frontend && npm run lint && npm run build
```
