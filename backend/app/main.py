import logging
import re

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routers import apartments, auth, checklists, contact, duties, feedback, rules, swaps

# Qualquer id de apartamento (hoje é o id público aleatório, ex.: k3Xq9vB2mTzA)
_FEEDBACK_POST = re.compile(r"/api/apartments/[^/]+/feedback/?(\?.*)?")


class HideFeedbackPosts(logging.Filter):
    """Tira do log de acesso o envio de apontamentos anônimos.

    O log guarda IP e horário; cruzado com as outras requisições do mesmo IP,
    entregaria o autor para quem opera o servidor.
    """

    def filter(self, record: logging.LogRecord) -> bool:
        args = record.args
        if isinstance(args, tuple) and len(args) >= 3:
            _, method, path = args[:3]
            if method == "POST" and _FEEDBACK_POST.fullmatch(str(path)):
                return False
        return True


logging.getLogger("uvicorn.access").addFilter(HideFeedbackPosts())

app = FastAPI(
    title="Quem Limpa Hoje",
    description="Organização da limpeza de apartamentos compartilhados.",
    version="0.1.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth, apartments, checklists, rules, duties, swaps, feedback, contact):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}
