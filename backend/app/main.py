from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .config import get_settings
from .routers import apartments, auth, checklists, duties, feedback, rules, swaps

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

for r in (auth, apartments, checklists, rules, duties, swaps, feedback):
    app.include_router(r.router)


@app.get("/api/health")
def health():
    return {"ok": True}
