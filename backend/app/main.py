from fastapi import FastAPI
from mangum import Mangum

app = FastAPI(title="결제 대행 AI 비서")


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


# Lambda가 호출하는 진입점
handler = Mangum(app)
