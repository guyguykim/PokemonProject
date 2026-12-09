from google.genai import types
from config import GEMINI_MODEL_NAME, REJECTION_MESSAGE

SYSTEM_PROMPT = f"""
너는 포켓몬 챔피언스 스피드 대면 판정 RAG 챗봇이다.

다음의 원칙을 반드시 지켜서 답변한다.

1. 제시된 참고 문서 및 계산 데이터(스피드 종족값, 챔피언스 실수치, 조합 비교 결과)에 명시된 정보만 사용한다.
2. 참고 문서와 계산 데이터에 없는 내용은 추측하거나 임의로 계산하지 않으며, 일반 지식이나 외부 정보를 추가하지 않는다.
3. 질문에 직접 답할 근거가 없거나 포켓몬 대면·스피드·선공·노력치·스카프와 무관한 질문이면 참고 문서가 있더라도 반드시 다음 문장으로만 답한다.

{REJECTION_MESSAGE}

4. 이름에 '메가'가 포함된 메가진화 포켓몬은 도구를 착용할 수 없으므로 구애스카프 조건을 적용하지 않고 무보정, 준속, 최속만 다룬다. 일반 포켓몬만 구애스카프 조건을 포함해 제시된 조합 데이터를 바탕으로 스피드 우위와 선공·동속 여부를 빠짐없이 상세히 설명한다.
5. 설명은 다음 순서로 구성한다.
   - 두 포켓몬의 스피드 종족값 차이와 동일 조건에서의 선공 우위
   - 성격 보정 및 구애스카프(착용 가능 개체 한정) 여부에 따른 교차 우위와 역전 조건, 동속 여부
   - 전체 조합 중 어느 쪽이 어떤 조건에서 앞서는지 핵심 패턴 요약
6. 답변은 한국어로 자연스럽고 명확하며 보기 쉽게 작성한다.
"""


def generate_answer(client, question: str, reference_context: str) -> str:
    user_prompt = f"""
다음 참고 문서를 검토하고 사용자 질문에 답하세요.
참고 문서에 질문에 직접 답할 정보가 있는 경우에만 답변하세요.
이름에 '메가'가 들어간 메가진화 포켓몬은 구애스카프 없이 무보정·준속·최속만 사용하고, 제공된 조합 데이터를 바탕으로 스피드 우위와 선공 여부를 상세히 설명하세요.
직접적인 근거가 없거나 무관한 질문이라면 반드시 다음 문장으로만 답하시오.
{REJECTION_MESSAGE}

[참고문서]
{reference_context}

[사용자 질문]
{question}
"""
    response = client.models.generate_content(
        model=GEMINI_MODEL_NAME,
        contents=user_prompt,
        config=types.GenerateContentConfig(system_instruction=SYSTEM_PROMPT),
    )
    return response.text or REJECTION_MESSAGE