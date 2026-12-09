import os
from contextlib import asynccontextmanager

import uvicorn
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from google import genai
from pydantic import BaseModel, Field

from config import (
    CHATBOT_DESC,
    CHATBOT_NAME,
    ENV_PATH,
    REJECTION_MESSAGE,
    STATIC_DIR,
    STATS_PATH,
)
from llm_service import generate_answer
from speed_engine import FORMULA_RULE_TEXT, build_exact_matchup_context, load_stats

SPEED_KEYWORDS = (
    "스피드",
    "스핏",
    "선공",
    "후공",
    "동속",
    "무보정",
    "준속",
    "최속",
    "노력치",
    "능력 포인트",
    "스카프",
    "구애스카프",
    "종족값",
    "실수치",
    "대면",
    "계산식",
    "공식",
    "vs",
)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1)


def create_gemini_client() -> genai.Client:
    load_dotenv(ENV_PATH)
    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(".env 파일에서 GEMINI_API_KEY를 찾을 수 없습니다.")
    return genai.Client(api_key=api_key)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"=== {CHATBOT_NAME} 초기화 (원본 스탯 실시간 계산 모드) ===")
    gemini_client = create_gemini_client()
    stats_rows = load_stats(STATS_PATH)
    print("불러온 원본 스탯 수:", len(stats_rows))

    app.state.gemini_client = gemini_client
    app.state.stats_rows = stats_rows
    print(f"=== {CHATBOT_NAME} 초기화 완료 ===")
    yield
    print(f"=== {CHATBOT_NAME} 서버 종료 ===")


app = FastAPI(title=CHATBOT_NAME, lifespan=lifespan)
STATIC_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.post("/ask")
def ask(request: QuestionRequest):
    print("\n[서버] POST /ask 요청을 받았습니다.")
    question = request.question.strip()
    if question == "":
        raise HTTPException(status_code=400, detail="질문을 입력하세요")

    gemini_client = app.state.gemini_client
    stats_rows = app.state.stats_rows

    print("\n==========================")
    print("사용자 질문 :", question)

    exact_ctx = build_exact_matchup_context(stats_rows, question)
    has_keyword = any(k in question.lower() for k in SPEED_KEYWORDS)

    if not exact_ctx and not has_keyword:
        print("대면 스피드 판정과 무관해 생성 모델을 호출하지 않습니다.")
        return {"answer": REJECTION_MESSAGE}

    reference_context = exact_ctx if exact_ctx else FORMULA_RULE_TEXT
    print("\n=== 생성 모델에 전달할 계산 데이터 ===")
    print(reference_context)

    try:
        answer = generate_answer(gemini_client, question, reference_context)
    except Exception as error:
        print("\n답변 생성 오류:", error)
        raise HTTPException(status_code=503, detail=str(error)) from error

    print("\n=== 생성된 답변 ===")
    print(answer)
    return {"answer": answer}


def main():
    print(f"{CHATBOT_NAME} - {CHATBOT_DESC}")
    uvicorn.run(app, host="127.0.0.1", port=8010)


if __name__ == "__main__":
    main()