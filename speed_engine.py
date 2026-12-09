import json
import math
import re
from pathlib import Path

FULL_CONDITIONS: list[tuple[str, str, bool]] = [
    ("무보정", "무보정", False),
    ("준속", "준속", False),
    ("최속", "최속", False),
    ("준속+구애스카프", "준속", True),
    ("최속+구애스카프", "최속", True),
]

MEGA_CONDITIONS: list[tuple[str, str, bool]] = [
    ("무보정", "무보정", False),
    ("준속", "준속", False),
    ("최속", "최속", False),
]

FORMULA_RULE_TEXT = (
    "[포켓몬 챔피언스 스피드 계산식 (원본 종족값 기반 실시간 계산)]\n"
    "- 무보정: 스피드 종족값 + 20\n"
    "- 준속: 스피드 종족값 + 52\n"
    "- 최속: floor((스피드 종족값 + 52) * 1.1)\n"
    "- 구애스카프 착용 시: floor(실수치 * 1.5)\n"
    "- 단, 이름에 '메가'가 포함된 메가진화 개체는 도구를 착용할 수 없으므로 "
    "구애스카프 조건 없이 무보정, 준속, 최속만 계산한다.\n"
    "- 실수치가 높은 쪽이 선공이며, 같으면 동속이다."
)


def load_stats(stats_path: Path) -> list[dict]:
    if not stats_path.exists():
        raise FileNotFoundError(f"스탯 파일을 찾을 수 없습니다: {stats_path}")
    return json.loads(stats_path.read_text(encoding="utf-8"))


def get_base_spe(row: dict) -> int:
    stats = row.get("stats")
    if isinstance(stats, dict) and stats.get("spe") is not None:
        return int(stats["spe"])
    return int(row["스피드"])


def get_label(row: dict) -> str:
    name = (row.get("display_name") or row.get("이름") or "").strip()
    form = (row.get("폼") or "").strip()
    if form and form != "base" and form not in name:
        return f"{name} ({form})"
    return name or "이름미상"


def is_mega_pokemon(row: dict) -> bool:
    label = get_label(row)
    name = (row.get("이름") or "").strip()
    disp = (row.get("display_name") or "").strip()
    form = (row.get("폼") or "").strip().lower()
    return ("메가" in label) or ("메가" in name) or ("메가" in disp) or ("mega" in form)


def calc_champions_speed(base_spe: int, rank: str = "최속", scarf: bool = False) -> int:
    """
    포켓몬 챔피언스 기준 스피드 실수치 계산 (스탯당 최대 32 포인트)
    - 무보정 (0, 보정 1.0): 종족값 + 20
    - 준속 (32, 보정 1.0): 종족값 + 52
    - 최속 (32, 보정 1.1): floor((종족값 + 52) * 1.1)
    - 구애스카프 적용 시: floor(실수치 * 1.5)
    """
    rank = rank.strip()
    if rank == "무보정":
        val = base_spe + 20
    elif rank == "준속":
        val = base_spe + 52
    else:
        val = math.floor((base_spe + 52) * 1.1)

    if scarf:
        val = math.floor(val * 1.5)
    return val


def build_speed_table(row: dict) -> dict:
    base_spe = get_base_spe(row)
    mega = is_mega_pokemon(row)
    conds = MEGA_CONDITIONS if mega else FULL_CONDITIONS

    speeds = {
        cond_name: calc_champions_speed(base_spe, rank, scarf)
        for cond_name, rank, scarf in conds
    }
    return {
        "pokemon": get_label(row),
        "dex": str(row.get("도감번호", "")),
        "base_speed": base_spe,
        "is_mega": mega,
        "scarf_allowed": not mega,
        "champions_speed": speeds,
    }


def _norm_name(text: str) -> str:
    return re.sub(r"[\s\-_()（）·/]+", "", text or "").lower()


def match_pokemon_in_question(stats_rows: list[dict], question: str, limit: int = 2) -> list[dict]:
    q = _norm_name(question)
    if not q:
        return []

    scored_matches: list[tuple[int, int, dict]] = []
    seen_keys = set()

    for idx, r in enumerate(stats_rows):
        label = get_label(r)
        name = (r.get("이름") or "").strip()
        disp = (r.get("display_name") or "").strip()
        form = (r.get("폼") or "").strip()

        raw_candidates = [disp, name, label]
        if name and form and form != "base":
            raw_candidates.append(f"{name}{form}")
            raw_candidates.append(f"{disp}{form}")

        matched_lengths = [
            len(_norm_name(c))
            for c in raw_candidates
            if _norm_name(c) and _norm_name(c) in q
        ]
        if not matched_lengths:
            continue

        key = (str(r.get("도감번호", "")), form, label)
        if key in seen_keys:
            continue
        seen_keys.add(key)

        best_len = max(matched_lengths)
        scored_matches.append((best_len, -idx, r))

    scored_matches.sort(key=lambda item: (item[0], item[1]), reverse=True)

    selected: list[dict] = []
    selected_norms: list[str] = []

    for _, _, r in scored_matches:
        label = get_label(r)
        name = (r.get("이름") or "").strip()
        disp = (r.get("display_name") or "").strip()
        form = (r.get("폼") or "").strip()

        raw_candidates = [disp, name, label]
        if name and form and form != "base":
            raw_candidates.append(f"{name}{form}")
            raw_candidates.append(f"{disp}{form}")

        hit_norms = [_norm_name(c) for c in raw_candidates if _norm_name(c) and _norm_name(c) in q]

        if hit_norms and any(h in prev for h in hit_norms for prev in selected_norms):
            continue

        selected.append(r)
        selected_norms.extend(hit_norms)
        if len(selected) >= limit:
            break

    return selected


def _format_speed_summary(tbl: dict) -> str:
    sp = tbl["champions_speed"]
    if tbl["is_mega"]:
        return (
            f"- {tbl['pokemon']} [메가진화·구애스카프 불가]: 스피드 종족값 {tbl['base_speed']} | "
            f"무보정 {sp['무보정']}, 준속 {sp['준속']}, 최속 {sp['최속']}"
        )
    return (
        f"- {tbl['pokemon']}: 스피드 종족값 {tbl['base_speed']} | "
        f"무보정 {sp['무보정']}, 준속 {sp['준속']}, 최속 {sp['최속']}, "
        f"준속스카프 {sp['준속+구애스카프']}, 최속스카프 {sp['최속+구애스카프']}"
    )


def build_all_combinations_text(p1_tbl: dict, p2_tbl: dict) -> str:
    n1 = p1_tbl["pokemon"]
    n2 = p2_tbl["pokemon"]
    sp1 = p1_tbl["champions_speed"]
    sp2 = p2_tbl["champions_speed"]

    c1_list = list(sp1.keys())
    c2_list = list(sp2.keys())
    common_conds = [c for c in c1_list if c in c2_list]

    lines = [
        "[두 포켓몬 기본 정보 (포켓몬 챔피언스 기준)]",
        _format_speed_summary(p1_tbl),
        _format_speed_summary(p2_tbl),
        "",
        "[동일 조건 비교]",
    ]
    for cond_name in common_conds:
        s1, s2 = sp1[cond_name], sp2[cond_name]
        winner = f"{n1} 선공" if s1 > s2 else (f"{n2} 선공" if s2 > s1 else "동속")
        lines.append(f"- {cond_name} vs {cond_name}: {n1}({s1}) vs {n2}({s2}) -> {winner}")

    total_combos = len(c1_list) * len(c2_list)
    lines.append("")
    lines.append(f"[전체 {total_combos}가지 조건 조합 비교 ({n1} 조건 vs {n2} 조건)]")
    for c1_name in c1_list:
        for c2_name in c2_list:
            s1, s2 = sp1[c1_name], sp2[c2_name]
            winner = f"{n1} 우위" if s1 > s2 else (f"{n2} 우위" if s2 > s1 else "동속")
            lines.append(f"- [{n1} {c1_name}({s1})] vs [{n2} {c2_name}({s2})] -> {winner}")

    return "\n".join(lines)


def build_exact_matchup_context(stats_rows: list[dict], question: str) -> str:
    found = match_pokemon_in_question(stats_rows, question, limit=2)
    if len(found) == 2:
        t1 = build_speed_table(found[0])
        t2 = build_speed_table(found[1])
        return f"{FORMULA_RULE_TEXT}\n\n{build_all_combinations_text(t1, t2)}"
    if len(found) == 1:
        t1 = build_speed_table(found[0])
        return (
            f"{FORMULA_RULE_TEXT}\n\n"
            "[단일 포켓몬 스피드 수치 (포켓몬 챔피언스 기준)]\n"
            + json.dumps(t1, ensure_ascii=False, indent=2)
        )
    return ""