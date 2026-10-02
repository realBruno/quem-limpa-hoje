# Quem limpa hoje?

Escala de limpeza para apartamentos compartilhados (repúblicas, residência estudantil). Cada apartamento tem um código de convite, monta a própria dinâmica de limpeza e acompanha quem está na vez, o checklist do dia, as trocas e os apontamentos anônimos.

## O que já funciona

- **Aprovação de entrada e apartamento trancado**: o admin pode exigir aprovação para quem usa o código, e trancar o apartamento para ninguém entrar.
- **Apartamentos com código de convite** (formato `K7QM-3XRT`). Uma pessoa pode estar em vários apartamentos. O admin pode gerar um código novo a qualquer momento, e o antigo deixa de valer. O código também muda sozinho sempre que alguém sai, é removido ou exclui a conta.
- **Regras de escala flexíveis**, combinadas como o apartamento quiser:
  - *dia fixo por pessoa* (cada um escolhe o seu dia útil);
  - *rodízio* em dias da semana escolhidos, passando a cada semana, a cada 2 semanas ou a cada ocorrência;
  - ocorrências de vários dias (fim de semana = sábado + domingo);
  - deslocamento no rodízio (o banheiro de quarta fica com quem pega o fim de semana seguinte).
- **Checklist por dia de limpeza**: quem está na vez vai marcando os itens, e todos veem o progresso.
- **Trocas**: pedir que alguém cubra o seu dia (para uma pessoa ou aberto para a casa) ou trocar de dia com alguém, com motivo opcional. O app registra quem cobriu quem.
- **Apontamentos** sobre uma limpeza ou sobre um item específico dela, **anônimos ou com nome** (o apartamento escolhe), com resposta de quem estava na vez e moderação pelo admin.
- **Mudar o dia só numa semana**: quem está na vez passa a limpeza para um dia livre da mesma semana (ex.: da quarta para a terça, que não é de ninguém). Na semana seguinte volta ao normal.
- **Ausências (viagem)**: o morador, ou o admin por ele, marca um período fora. Os dias dele saem da escala e os revezamentos giram entre quem ficou; na volta, ele entra de novo nos ciclos sozinho, sem precisar sair do apartamento.
- **Ajuste manual do admin** num dia específico (passar para outra pessoa, cancelar num feriado).
- **Modelo pronto** para começar (limpeza da semana com um dia para cada um, faxina de fim de semana e banheiro em revezamento) ou começar do zero.

## Rodar com Docker

```bash
cp .env.example .env        # troque POSTGRES_PASSWORD e JWT_SECRET (o compose não sobe sem eles)
docker compose up -d --build
docker compose exec api python -m app.seed   # opcional: dados de demonstração
```

Abra http://localhost:8080. Com os dados de demonstração, entre com `matheus@example.com` (admin), `stenio@example.com`, `joao@example.com` ou `gilvaldo@example.com`, todos com a senha `senha-demo-123`.

## Rodar em desenvolvimento

Precisa de Python 3.11+, Node 20+ e um Postgres. O do Docker serve: `docker compose up -d db` sobe só o banco, na porta 5432 desta máquina.

```bash
# API
cd backend
pip install -r requirements.txt -r requirements-dev.txt
export DATABASE_URL=postgresql+psycopg://qlh:<POSTGRES_PASSWORD do .env>@localhost:5432/qlh
alembic upgrade head
python -m app.seed               # opcional
uvicorn app.main:app --reload    # http://localhost:8000/docs

# Front (outro terminal)
cd frontend
npm install
npm run dev                      # http://localhost:5173 (repassa /api para a porta 8000)
```

Testes da API (usam SQLite por padrão, sem precisar de nada instalado):

```bash
cd backend
pytest
TEST_DATABASE_URL=postgresql+psycopg://... pytest   # para rodar no Postgres
```

## E-mail

O app manda e-mail para confirmar a conta e para "esqueci minha senha", por SMTP. Qualquer provedor serve; dois gratuitos:

**Gmail** (até ~500 e-mails por dia):
1. Ative a verificação em duas etapas na conta Google.
2. Crie uma senha de app em https://myaccount.google.com/apppasswords.
3. No `.env`:
   ```
   SMTP_HOST=smtp.gmail.com
   SMTP_PORT=587
   SMTP_USER=seu-email@gmail.com
   SMTP_PASSWORD=a-senha-de-app-de-16-letras
   SMTP_FROM=Quem limpa hoje? <seu-email@gmail.com>
   APP_URL=https://endereco-do-site
   ```

**Brevo** (300 por dia no plano grátis): `SMTP_HOST=smtp-relay.brevo.com`, porta 587, usuário e chave SMTP do painel.

**Sugestões dos usuários**: com `FEEDBACK_TO=seu-email@...` no `.env`, aparece no app um formulário de sugestões e comentários (em `/sugestoes`, ligado à FAQ e a Ajustes), que chega por e-mail nesse endereço, com *Responder* indo direto para quem escreveu. Sem `FEEDBACK_TO`, o formulário fica escondido.

Sem `SMTP_HOST`, nada é enviado: em desenvolvimento a mensagem (com o link) aparece no log da API; em produção (`COOKIE_SECURE=true`) só um aviso, porque o link dá acesso à conta.

## Login com Google

Com as credenciais configuradas, a tela de entrar ganha o botão **Continuar com Google**. Primeiro acesso cria a conta (e-mail já confirmado); se já existe conta com o mesmo e-mail, entra nela.

1. Em [console.cloud.google.com](https://console.cloud.google.com), crie um projeto e configure a **tela de permissão OAuth** (tipo *Externo*, nome do app e e-mail de contato).
2. Em **Credenciais → Criar credenciais → ID do cliente OAuth**, escolha **Aplicativo da Web**.
3. Em **URIs de redirecionamento autorizados**, coloque `{APP_URL}/api/auth/google/callback`, por exemplo `http://localhost:8080/api/auth/google/callback` e o endereço de produção.
4. No `.env`:
   ```
   GOOGLE_CLIENT_ID=123...apps.googleusercontent.com
   GOOGLE_CLIENT_SECRET=GOCSPX-...
   ```
   O `APP_URL` precisa ser o mesmo endereço cadastrado no passo 3.

Sem as credenciais, o botão não aparece.

## Captcha

Proteção contra robôs com o [Cloudflare Turnstile](https://www.cloudflare.com/products/turnstile/) (gratuito):

- **Login**: só aparece depois de 3 senhas erradas para o mesmo e-mail ou IP (em 15 minutos). A partir daí, o captcha é conferido **antes** da senha.
- **Cadastro**, **"esqueci minha senha"** e **sugestões sem login**: sempre.

Para ligar, crie um widget em *Cloudflare → Turnstile* (domínio do site) e coloque no `.env`:

```
TURNSTILE_SITE_KEY=0x4AAAA...
TURNSTILE_SECRET_KEY=0x4AAAA...
```

Para testar sem conta na Cloudflare, use as chaves de teste oficiais, que sempre passam: `TURNSTILE_SITE_KEY=1x00000000000000000000AA` e `TURNSTILE_SECRET_KEY=1x0000000000000000000000000000000AA`. Sem as chaves, o captcha fica desligado.

## Como a escala funciona por dentro

A escala **não é salva dia a dia**. Ela é calculada a partir das regras (`schedule_rules` + `rule_slots`). O banco guarda só o que foge da regra:

| Tabela | Guarda |
|---|---|
| `duty_overrides` | dias reatribuídos (por troca ou ajuste do admin) ou cancelados |
| `duty_checks` | itens do checklist marcados |
| `swap_requests` | pedidos de troca e cobertura |
| `feedback` | apontamentos anônimos |

Um dia de limpeza é identificado por `(rule_id, data)`. Para um rodízio, a pessoa da vez é:

```
passos = semanas (ou ocorrências) desde a data-âncora ÷ período
pessoa = ordem[(passos + deslocamento) mod número_de_pessoas]
```

Por isso o banheiro fica ligado ao fim de semana: as duas regras têm a mesma ordem e o banheiro tem deslocamento 1.

**Editar uma regra não reescreve o passado.** Se a regra já estava valendo, ela é encerrada ontem e uma nova versão começa hoje. Trocas, marcações e apontamentos de hoje em diante migram para a versão nova.

**Quando alguém entra ou sai**, o número de pessoas no rodízio muda e a vez pode mudar. Em Ajustes, na regra, "De quem é a próxima vez?" acerta isso e aplica o mesmo ajuste às regras ligadas (fim de semana e banheiro juntos).

## Decisões de segurança

- **Anonimato por construção**: a tabela `feedback` não tem coluna de autor nem horário de criação. O id é um UUID aleatório e os apontamentos são publicados em lote no horário do apartamento (20h por padrão), para ninguém deduzir o autor pela hora. A resposta da API é idêntica para todos, inclusive para quem escreveu.
  - O envio de apontamento não entra no log de acesso do nginx nem do uvicorn (IP + horário entregariam o autor).
  - Só existe em apartamentos com 3 moradores ou mais: com 2, quem é apontado sabe quem escreveu.
  - Limite de 5 por pessoa por dia, contado só em memória (nunca no banco nem em log).
  - O que isso **não** cobre: quem administra o servidor com acesso ao Postgres ainda consegue estimar a ordem das escritas (colunas internas como `xmin`) e, com esforço, cruzar com outras ações. O anonimato vale entre moradores; quem opera o servidor precisa ser de confiança.
- **Sessão em cookie `HttpOnly` + `SameSite=Lax`**: JavaScript não lê o token (reduz o impacto de XSS) e o cookie não vai em POSTs vindos de outros sites (CSRF). Em produção, use HTTPS e `COOKIE_SECURE=true`.
- **Segredos obrigatórios**: o compose não sobe sem `JWT_SECRET` e `POSTGRES_PASSWORD` no `.env`. Com `COOKIE_SECURE=true`, a API também se recusa a subir se o `JWT_SECRET` for um dos valores de exemplo do repositório ou tiver menos de 32 caracteres (com um segredo conhecido, qualquer um geraria o token de qualquer usuário).
- **Cabeçalhos do nginx**: CSP só com scripts do próprio site, `X-Frame-Options`, `Permissions-Policy` e HSTS (vale quando há HTTPS na frente).
- **Isolamento entre apartamentos**: todo acesso passa por `current_membership`, que confere se você é membro ativo do apartamento da URL. Quem não é recebe 404, e não 403, para não confirmar que o apartamento existe.
- **Ids que não dá para adivinhar**: o apartamento aparece na URL e na API por um id público aleatório (`/a/k3Xq9vB2mTzA`, 72 bits), não pelo número do banco, e o id de usuário não sai na API. Os demais ids (regras, trocas, moradores) só são acessíveis dentro de um apartamento em que você é membro.
- **Código de convite**: 8 caracteres de um alfabeto de 31 (~850 bilhões de combinações), com limite de 10 tentativas a cada 15 minutos por usuário.
- **Links por e-mail** (confirmar e-mail, redefinir senha): tokens assinados com propósito próprio, que não servem como sessão e vice-versa. O de senha vale 1 hora e uma vez só (muda junto com a senha). "Esqueci minha senha" responde igual exista ou não a conta, e o envio roda depois da resposta. O token sai da barra de endereço assim que a página abre.
- **Senha forte**: em vez de regras de composição, a força é estimada com o [zxcvbn](https://github.com/dwolfhub/zxcvbn-python) (nota mínima 3 de 4). Sequências, repetições, teclas vizinhas, datas, senhas conhecidas e o próprio nome ou e-mail são recusados, com a explicação em português. Vale no cadastro, na troca e na redefinição.
- **Login com Google** (opcional): fluxo *authorization code* no servidor, com `state` e PKCE, em cookie assinado de 10 minutos; o `id_token` vem direto do Google por TLS e tem `aud`, `iss`, `exp` e `email_verified` conferidos. Ao ligar o Google a uma conta com e-mail **não confirmado**, a senha antiga deixa de valer e as sessões caem (proteção contra quem cadastra o e-mail de outra pessoa antes). O `next` só aceita caminhos internos.
- **Captcha** (opcional, Cloudflare Turnstile): no login depois de 3 senhas erradas, e sempre no cadastro, no "esqueci minha senha" e nas sugestões sem login. A CSP libera só `challenges.cloudflare.com`.
- **Login**: senhas com bcrypt, limite de tentativas por e-mail e por IP, e o bcrypt roda mesmo quando o e-mail não existe, para o tempo de resposta não revelar quais contas existem.

## Limitações conhecidas e próximos passos

- O limitador de tentativas fica em memória. Com mais de uma instância da API, mova para o Redis (a interface em `app/ratelimit.py` já está pronta para isso).
- O cadastro responde "e-mail já existe", o que revela contas. Se alguém cadastrar o seu e-mail antes de você, "esqueci minha senha" devolve a conta a quem recebe os e-mails.
- Em apartamentos muito pequenos, o anonimato tem limite: o jeito de escrever ou o contexto podem entregar o autor. O lote diário reduz, mas não elimina.
- Sem notificações ainda. O próximo passo natural é um lembrete por e-mail ou push no dia da limpeza.
- Sem histórico de "quem deve dia a quem" além da contagem de coberturas.

## Estrutura

```
backend/
  app/
    models.py       modelo de dados
    scheduling.py   motor de escala (funções puras)
    services.py     versões de regra, entrada e saída de moradores
    presets.py      modelo pronto
    routers/        auth, apartamentos, checklists, regras, escala, trocas, apontamentos
  alembic/          migrações
  tests/            testes do motor e da API
frontend/
  src/pages/        Hoje, Escala, Dia, Trocas, Apontamentos, Ajustes
  src/styles.css    paleta roxa/lilás, modo claro e escuro
docker-compose.yml  Postgres + API + front (nginx)
```
