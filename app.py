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
    DOC_PATH,
    ENV_PATH,
    MIN_SIMILARITY,
    REJECTION_MESSAGE,
    STATIC_DIR,
    STATS_PATH,
    TOP_K,
)
from embedding_service import load_or_create_doc_index
from llm_service import generate_answer
from retrieval_service import filter_results_by_similarity, retrieve_docs_by_embedding
from speed_engine import build_exact_matchup_context, build_rag_docs_from_stats, load_stats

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


def build_reference_context(retrieval_results: list[dict], exact_matchup_context: str = "") -> str:
    reference_parts = []
    if exact_matchup_context:
        reference_parts.append(exact_matchup_context)

    for rank, result in enumerate(retrieval_results, start=1):
        doc = result["document"]
        doc_id = doc["id"]
        title = doc.get("title") or "(제목 없음)"
        source = doc.get("source") or "(출처 없음)"
        content = doc["content"]
        reference_parts.append(
            f"[참고 문서 {rank}]\n"
            f"문서 ID: {doc_id}\n"
            f"제목: {title}\n"
            f"출처: {source}\n"
            f"내용: {content}"
        )
    return "\n\n".join(reference_parts)


@asynccontextmanager
async def lifespan(app: FastAPI):
    print(f"=== {CHATBOT_NAME} 초기화 ===")
    gemini_client = create_gemini_client()

    stats_rows = load_stats(STATS_PATH)
    documents = build_rag_docs_from_stats(stats_rows, DOC_PATH)
    print("불러온 스탯 수:", len(stats_rows))
    print("불러온 지식 문서 수:", len(documents))

    doc_index = load_or_create_doc_index(gemini_client, documents)
    app.state.gemini_client = gemini_client
    app.state.stats_rows = stats_rows
    app.state.doc_index = doc_index
    print("사용할 문서 인덱스 수:", len(doc_index))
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
    doc_index = app.state.doc_index

    print("\n==========================")
    print("사용자 질문 :", question)

    exact_ctx = build_exact_matchup_context(stats_rows, question)
    has_speed_intent = bool(exact_ctx) or any(k in question.lower() for k in SPEED_KEYWORDS)

    retrieval_results = retrieve_docs_by_embedding(gemini_client, doc_index, question, top_k=TOP_K)
    filtered_results = filter_results_by_similarity(retrieval_results, max(MIN_SIMILARITY, 0.58))

    if not has_speed_intent or (not exact_ctx and len(filtered_results) == 0):
        print("대면 스피드 판정과 무관하거나 근거가 부족해 생성 모델을 호출하지 않습니다.")
        return {"answer": REJECTION_MESSAGE}

    reference_context = build_reference_context(filtered_results, exact_ctx)
    print("\n=== 생성 모델에 전달할 참고 문서 ===")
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