from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from webdriver_manager.chrome import ChromeDriverManager
from urllib.parse import urlparse, parse_qs
import json
import re
import time


def extract_first_text(driver, selectors: list[str]) -> str:
    """여러 CSS 선택자 후보 중 처음으로 텍스트가 잡히는 값을 반환"""
    for selector in selectors:
        try:
            elements = driver.find_elements(By.CSS_SELECTOR, selector)
            for el in elements:
                text = el.text.strip()
                if text:
                    return text
        except Exception:
            continue
    return ""


def parse_dex_and_form_from_url(url: str) -> tuple[str, str]:
    """URL에서 도감번호(/pokedex/3)와 폼(?form=venusaur-mega)을 보조 추출"""
    parsed = urlparse(url)
    path_match = re.search(r"/pokedex/([^/?#]+)", parsed.path)
    dex_from_url = path_match.group(1) if path_match else ""

    query_params = parse_qs(parsed.query)
    form_from_url = query_params.get("form", [""])[0]
    return dex_from_url, form_from_url


def parse_dex_number(raw_dex: str, fallback_url_dex: str) -> str:
    """도감번호 문자열(#0003, No.3, 3 등)에서 숫자 부분 추출"""
    match = re.search(r"\d+", raw_dex or "")
    if match:
        return match.group(0)
    url_match = re.search(r"\d+", fallback_url_dex or "")
    return url_match.group(0) if url_match else ""


def crawl_pokemon_with_selenium():
    # 1. 브라우저 설정
    options = Options()
    # options.add_argument("--headless")  # 브라우저 창을 안 띄우려면 이 줄의 주석을 해제하세요.

    service = Service(ChromeDriverManager().install())
    driver = webdriver.Chrome(service=service, options=options)

    all_pokemon_urls = []

    # 2. 1페이지부터 7페이지까지 반복하며 포켓몬 링크 수집
    for page in range(1, 8):
        if page == 1:
            page_url = "https://pkmnchamps.com/pokedex"
        else:
            page_url = f"https://pkmnchamps.com/pokedex?page={page}"

        print(f"\n[{page}/7 페이지] 포켓몬 목록 수집 중... ({page_url})")
        driver.get(page_url)
        time.sleep(2)  # 페이지 렌더링 대기

        link_selector = "body > main > div > div > div.grid > a"

        try:
            WebDriverWait(driver, 10).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, link_selector))
            )
            elements = driver.find_elements(By.CSS_SELECTOR, link_selector)

            page_url_count = 0
            for elem in elements:
                href = elem.get_attribute("href")
                if href:
                    all_pokemon_urls.append(href)
                    page_url_count += 1
            print(f"-> 이 페이지에서 {page_url_count}개의 링크 수집 완료")

        except Exception:
            print(f"-> [오류] {page}페이지에서 링크를 찾지 못했습니다.")

    # 전체 링크 중복 제거 (순서 유지)
    all_pokemon_urls = list(dict.fromkeys(all_pokemon_urls))
    print(f"\n총 {len(all_pokemon_urls)}개의 전체 포켓몬 링크를 찾았습니다! 상세 데이터 수집을 시작합니다.\n")

    results = []

    # 3. 수집된 모든 포켓몬 상세 페이지 순회
    for url in all_pokemon_urls:
        print(f"데이터 수집 중: {url}")
        driver.get(url)
        time.sleep(2)  # 상세 페이지 렌더링 대기

        def get_stat(selector):
            try:
                return driver.find_element(By.CSS_SELECTOR, selector).text.strip()
            except Exception:
                return ""

        url_dex, url_form = parse_dex_and_form_from_url(url)

        # [수정 포인트] 상세 페이지의 이름 / 도감번호 선택자 (사이트 구조에 맞게 조정 가능)
        raw_name = extract_first_text(driver, [
            "body > main > div > div h1",
            "body > main h1",
            "main h1",
            "h1"
        ])

        raw_dex = extract_first_text(driver, [
            "body > main > div > div span[class*='dex']",
            "body > main span[class*='dex']",
            "main span",
            "main p"
        ])

        dex_number = parse_dex_number(raw_dex, url_dex)

        # 이름 텍스트에 도감번호(#0003 등)가 붙어 있는 경우 정리
        clean_name = re.sub(r"#?\d+\s*", "", raw_name).strip() if raw_name else ""
        if not clean_name and url_form:
            clean_name = url_form

        data = {
            "도감번호": dex_number,
            "이름": clean_name,
            "폼": url_form,
            "url": url,
            "HP": get_stat('body > main > div > section > dl > div:nth-child(1) > dd'),
            "공격": get_stat('body > main > div > section > dl > div:nth-child(2) > dd'),
            "방어": get_stat('body > main > div > section > dl > div:nth-child(3) > dd'),
            "특수공격": get_stat('body > main > div > section > dl > div:nth-child(4) > dd'),
            "특수방어": get_stat('body > main > div > section > dl > div:nth-child(5) > dd'),
            "스피드": get_stat('body > main > div > section > dl > div:nth-child(6) > dd'),
            "합계": get_stat('body > main > div > section > dl > div:nth-child(7) > dd'),
        }
        results.append(data)

    # 4. 브라우저 종료 및 JSON 파일 저장
    driver.quit()

    output_filename = 'pokemon_stats_all.json'
    with open(output_filename, 'w', encoding='utf-8') as f:
        json.dump(results, f, ensure_ascii=False, indent=4)

    print(f"\n모든 수집이 완료되었습니다! '{output_filename}' 파일을 확인해 주세요.")


if __name__ == "__main__":
    crawl_pokemon_with_selenium()
