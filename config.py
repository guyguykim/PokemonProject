from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
STATIC_DIR = BASE_DIR / "static"

STATS_PATH = DATA_DIR / "pokemon_stats_named.json"
DOC_PATH = DATA_DIR / "speed_docs.json"
EMD_PATH = DATA_DIR / "embedding_index.json"
ENV_PATH = BASE_DIR / ".env"

CHATBOT_NAME = "포켓몬 챔피언스 스피드 대면 챗봇"
CHATBOT_DESC = "두 포켓몬 대면의 노력치(무보정·준속·최속) 및 구애스카프 전체 경우의 수 스피드 우위를 판정합니다."

EMBEDDING_MODEL_NAME = "gemini-embedding-2"
EMBEDDING_DIMENSION = 768
TOP_K = 3
MIN_SIMILARITY = 0.45

GEMINI_MODEL_NAME = "gemini-3.1-flash-lite"
REJECTION_MESSAGE = "제공된 포켓몬 스탯 및 스피드 기준 데이터에서는 확인할 수 없습니다."