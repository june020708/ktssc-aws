from fastapi import FastAPI
from mangum import Mangum

from app.r2.router import router as r2_router

app = FastAPI(title="결제 대행 AI 비서")
app.include_router(r2_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Lambda가 호출하는 진입점
handler = Mangum(app)
