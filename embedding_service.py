import json
import time

from google import genai
from google.genai import types
from google.genai.errors import ClientError

from config import EMBEDDING_DIMENSION, EMBEDDING_MODEL_NAME, EMD_PATH


def prepare_question_for_embedding(question: str) -> str:
    return f"task: question answering | query: {question}"


def prepare_document_for_embedding(document: dict) -> str:
    title = document.get("title", "none")
    content = document["content"]
    return f"title: {title} | text: {content}"


def create_embedding(client: genai.Client, text: str) -> list[float]:
    result = client.models.embed_content(
        model=EMBEDDING_MODEL_NAME,
        contents=text,
        config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSION),
    )
    return result.embeddings[0].values


def _embed_batch_with_retry(
    client: genai.Client,
    texts: list[str],
    max_retries: int = 5,
) -> list[list[float]]:
    for attempt in range(1, max_retries + 1):
        try:
            result = client.models.embed_content(
                model=EMBEDDING_MODEL_NAME,
                contents=texts,
                config=types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSION),
            )
            return [emb.values for emb in result.embeddings]
        except ClientError as e:
            if "429" in str(e) and attempt < max_retries:
                wait_sec = 30 * attempt
                print(f"[RPM 제한 429] {wait_sec}초 대기 후 재시도합니다... ({attempt}/{max_retries})")
                time.sleep(wait_sec)
            else:
                raise


def create_document_index(
    client: genai.Client,
    docs: list[dict],
    batch_size: int = 50,
    sleep_sec: float = 1.5,
) -> list[dict]:
    doc_index = []
    print("\n=== 문서 임베딩 생성 (배치 모드) ===")
    total = len(docs)

    for start in range(0, total, batch_size):
        batch_docs = docs[start : start + batch_size]
        batch_texts = [prepare_document_for_embedding(doc) for doc in batch_docs]
        end = min(start + batch_size, total)
        print(f"{start + 1}~{end}/{total} 임베딩 요청 중...")

        embeddings = _embed_batch_with_retry(client, batch_texts)
        for doc, emb in zip(batch_docs, embeddings):
            doc_index.append({
                "document": doc,
                "embedding": emb,
            })

        if end < total and sleep_sec > 0:
            time.sleep(sleep_sec)

    print("\n=== 문서 임베딩 생성 완료 ===")
    return doc_index


def save_document_index(doc_index: list[dict]) -> None:
    EMD_PATH.parent.mkdir(parents=True, exist_ok=True)
    index_data = {
        "embedding_model": EMBEDDING_MODEL_NAME,
        "embedding_dimension": EMBEDDING_DIMENSION,
        "item": doc_index,
    }
    with open(EMD_PATH, "w", encoding="utf-8") as f:
        json.dump(index_data, f, ensure_ascii=False)
    print("임베딩 인덱스를 저장했습니다.", EMD_PATH)


def load_saved_index() -> dict:
    with open(EMD_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def load_or_create_doc_index(client: genai.Client, docs: list[dict]) -> list[dict]:
    if EMD_PATH.exists():
        try:
            print("저장된 임베딩 인덱스를 발견했습니다.")
            index_data = load_saved_index()
            if isinstance(index_data, dict) and isinstance(index_data.get("item"), list) and index_data["item"]:
                saved_model = index_data.get("embedding_model")
                saved_dim = index_data.get("embedding_dimension")
                if (saved_model and saved_model != EMBEDDING_MODEL_NAME) or (
                    saved_dim and saved_dim != EMBEDDING_DIMENSION
                ):
                    print(
                        f"[경고] 인덱스 설정 불일치 (저장됨: {saved_model}/{saved_dim}, "
                        f"현재: {EMBEDDING_MODEL_NAME}/{EMBEDDING_DIMENSION}). "
                        f"변경하려면 {EMD_PATH} 파일을 삭제 후 재실행하세요."
                    )
                return index_data["item"]
            print("임베딩 인덱스가 비어 있어 새로 생성합니다.")
        except Exception as e:
            print(f"임베딩 인덱스 읽기 실패({e})로 새로 생성합니다.")

    doc_index = create_document_index(client, docs)
    save_document_index(doc_index)
    return doc_index