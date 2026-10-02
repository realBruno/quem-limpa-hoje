FROM python:3.12-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Aplica as migrações e sobe a API.
# --forwarded-allow-ips='*': o IP do cliente vem do X-Forwarded-For que o nginx
# define (sem ele, todo mundo teria o IP do nginx e o limite de login por IP
# valeria para todos juntos). Seguro porque a porta 8000 não é publicada: só o
# nginx fala com a API, e ele sobrescreve o cabeçalho que vier do cliente.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --proxy-headers --forwarded-allow-ips='*'"]
