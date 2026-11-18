from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .routers import assets, community

app = FastAPI(
    title="TK Labels Digital Repository",
    description="Community-governed access to Indian tribal heritage records using Traditional Knowledge Labels.",
    version="1.0.0",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173", "http://localhost:4173"],
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(assets.router)
app.include_router(community.router)


@app.get("/api/health")
def health():
    return {"ok": True}
