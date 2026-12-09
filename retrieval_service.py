import math
from embedding_service import create_embedding, prepare_question_for_embedding


def cosine_similarity(vector_a: list[float], vector_b: list[float]) -> float:
    dot_product = 0.0
    magnitude_a = 0.0
    magnitude_b = 0.0

    for element_a, element_b in zip(vector_a, vector_b):
        dot_product += element_a * element_b
        magnitude_a += element_a * element_a
        magnitude_b += element_b * element_b

    magnitude_a = math.sqrt(magnitude_a)
    magnitude_b = math.sqrt(magnitude_b)

    if magnitude_a == 0.0 or magnitude_b == 0.0:
        return 0.0
    return dot_product / (magnitude_a * magnitude_b)


def retrieve_docs_by_embedding(
    client,
    doc_index: list[dict],
    question: str,
    top_k: int,
) -> list[dict]:
    question_text = prepare_question_for_embedding(question)
    question_embedding = create_embedding(client, question_text)
    retrieval_result = []

    for idx_item in doc_index:
        document = idx_item["document"]
        doc_embedding = idx_item["embedding"]
        similarity = cosine_similarity(question_embedding, doc_embedding)
        retrieval_result.append({
            "similarity": similarity,
            "document": document,
        })

    retrieval_result.sort(key=lambda result: result["similarity"], reverse=True)
    return retrieval_result[:top_k]


def filter_results_by_similarity(
    retrieval_results: list[dict],
    min_similarity: float,
) -> list[dict]:
    return [
        result for result in retrieval_results
        if result["similarity"] >= min_similarity
    ]