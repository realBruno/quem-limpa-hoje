#!/usr/bin/env bash
# Cria a branch de trabalho a partir de um card do board (issue do GitHub).
#
#   scripts/nova-branch.sh 25
#   -> fix/25-botao-de-voltar-sempre-leva-para-a-lista-de-apartamentos
#
# O prefixo vem da etiqueta do card (bug -> fix/, história -> us/, feature ->
# feat/, chore -> chore/, docs -> docs/). A branch sai da develop, fica ligada
# ao card no GitHub e o card vai para "Em dev" no board.
set -euo pipefail

REPO="realBruno/quem-limpa-hoje"
OWNER="realBruno"
PROJECT_TITLE="Quem limpa hoje?"

n="${1:?Uso: scripts/nova-branch.sh <número do card>}"

title=$(gh issue view "$n" -R "$REPO" --json title --jq .title)
labels=$(gh issue view "$n" -R "$REPO" --json labels --jq '.labels[].name')

# A primeira etiqueta de tipo que aparecer decide o prefixo (bug ganha de feature)
prefix=""
for pair in "bug:fix" "história:us" "chore:chore" "docs:docs" "feature:feat"; do
  label="${pair%%:*}"
  if grep -qx "$label" <<<"$labels"; then
    prefix="${pair#*:}"
    break
  fi
done
if [ -z "$prefix" ]; then
  echo "O card #$n não tem etiqueta de tipo (bug, história, feature, chore ou docs)." >&2
  exit 1
fi

# "Botão de voltar!" -> "botao-de-voltar" (sem acentos, até ~50 caracteres)
slug=$(printf '%s' "$title" \
  | iconv -f utf-8 -t ascii//TRANSLIT \
  | tr -d "~^'\`\"" \
  | tr '[:upper:]' '[:lower:]' \
  | sed -E 's/[^a-z0-9]+/-/g; s/^-+//; s/-+$//')
if [ ${#slug} -gt 50 ]; then  # corta no último hífen, sem quebrar palavra
  slug="${slug:0:51}"
  slug="${slug%-*}"
fi
branch="$prefix/$n-$slug"

git fetch -q origin develop
gh issue develop "$n" -R "$REPO" --base develop --name "$branch" --checkout
echo "Branch: $branch"

# Move o card para "Em dev" (precisa da permissão de projects no gh)
if ! project=$(gh project list --owner "$OWNER" --format json \
  --jq ".projects[] | select(.title == \"$PROJECT_TITLE\") | .number" 2>/dev/null) || [ -z "$project" ]; then
  echo "Aviso: não consegui acessar o board. Mova o card para \"Em dev\" à mão." >&2
  exit 0
fi
item=$(gh project item-list "$project" --owner "$OWNER" --format json --limit 500 \
  --jq ".items[] | select(.content.number == $n) | .id")
if [ -z "$item" ]; then
  item=$(gh project item-add "$project" --owner "$OWNER" \
    --url "https://github.com/$REPO/issues/$n" --format json --jq .id)
fi
project_id=$(gh project view "$project" --owner "$OWNER" --format json --jq .id)
field_id=$(gh project field-list "$project" --owner "$OWNER" --format json \
  --jq '.fields[] | select(.name == "Status") | .id')
option=$(gh project field-list "$project" --owner "$OWNER" --format json \
  --jq '.fields[] | select(.name == "Status") | .options[] | select(.name == "Em dev") | .id')
gh project item-edit --id "$item" --project-id "$project_id" --field-id "$field_id" \
  --single-select-option-id "$option" >/dev/null
echo "Card #$n movido para \"Em dev\"."
