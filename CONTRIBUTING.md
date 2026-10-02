# Como contribuir

Todo trabalho começa num **card** do [board](https://github.com/users/realBruno/projects/6) e vira uma branch com o número dele.

## Board

| Coluna | O que significa | Quem move |
|---|---|---|
| **Backlog** | ideia anotada, ainda sem detalhes | quem cria o card |
| **Para dev** | descrita, com critérios de aceite, pronta para começar | quem refina |
| **Em dev** | alguém está fazendo (tem branch) | `scripts/nova-branch.sh` |
| **Teste** | PR aberto ou já na `develop`/`hml`, esperando homologação | quem abre o PR |
| **Concluído** | em produção (`main`) | automático: o card fecha quando o PR chega na `main` |

Cada card tem **uma etiqueta de tipo**, que decide o prefixo da branch:

| Etiqueta | Prefixo | Exemplo (card 25) |
|---|---|---|
| `bug` | `fix/` | `fix/25-botao-de-voltar-sempre-leva-para-a-lista-de` |
| `história` | `us/` | `us/18-aprovar-pedidos-de-entrada-e-trancar-o-apartamento` |
| `feature` | `feat/` | `feat/21-arrastar-para-mudar-a-ordem-do-revezamento` |
| `chore` | `chore/` | `chore/31-fixar-fim-de-linha-lf-no-repositorio-gitattributes` |
| `docs` | `docs/` | `docs/40-guia-de-instalacao` |

Etiquetas extras (`segurança`, `ux`) só ajudam a filtrar.

## Começar um card

```bash
scripts/nova-branch.sh 25
```

O script lê o título e a etiqueta do card, monta o nome (`fix/25-...`), cria a branch a partir da `develop` já **ligada ao card** no GitHub, faz o checkout e move o card para **Em dev**.

À mão, o equivalente é:

```bash
gh issue develop 25 --base develop --name fix/25-botao-de-voltar --checkout
```

## Branches

| Branch | Para quê | Recebe merge de |
|---|---|---|
| `main` | produção: o que está no ar | `hml` (release) e `hotfix/*` |
| `hml` | homologação: testar antes de publicar | `develop` |
| `develop` | integração do que está pronto | branches de trabalho |

Ninguém faz commit direto em `main`, `hml` ou `develop`: tudo entra por pull request, com o CI passando.

As branches de trabalho saem de `develop` e voltam para `develop`. A exceção é `hotfix/<card>-...`, que sai da `main`.

```
fix/25-x  ──PR──▶  develop  ──PR──▶  hml  ──PR──▶  main
                                                    │
hotfix/40-y ─────────────PR─────────────────────────┘
            (depois, main é mesclada de volta em hml e develop)
```

## Pull request

- O modelo do PR já traz `Closes #<card>`: preencha com o número. Assim o card **fecha sozinho quando a mudança chega na `main`** (o GitHub só fecha cards por merges na branch padrão). Até lá, ele fica em **Teste**.
- Ao abrir o PR, mova o card para **Teste**.

## Dependências do backend

As versões ficam **travadas** em `backend/requirements.txt` (exatas, com hashes), gerado a partir de `backend/requirements.in`; o mesmo para `requirements-dev`. Nada muda de versão sem alguém pedir.

- **Adicionar ou mudar uma dependência**: edite o `.in` e rode `scripts/travar-dependencias.sh` (precisa do Docker).
- **Atualizar tudo**: `scripts/travar-dependencias.sh --upgrade`, num PR próprio, com o CI rodando.
- Não edite os `.txt` à mão.

## Commits

Mensagens no formato [Conventional Commits](https://www.conventionalcommits.org/pt-br/), em português:

```
fix: membro removido não volta com o código antigo
feat(trocas): pedido aberto para a casa toda
chore: CI com pytest e build do front
```

## Antes de abrir o pull request

Se o PR mexe no modelo (`models.py`), crie a migração (`alembic revision --autogenerate -m "..."`) e revise o arquivo gerado. O CI confere num Postgres que as migrações sobem do zero, que **nenhuma está faltando** (`alembic check`), que todas descem e sobem de novo, e roda a suíte inteira também no Postgres.


```bash
cd backend && pytest
cd frontend && npm run lint && npm run build
```
