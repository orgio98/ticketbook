#!/usr/bin/env python3
"""
나의 티켓북 — 지난 공연 아카이브 만들기 (GitHub Actions에서 매일 실행)

KOPIS(공연예술통합전산망)에서 지역·장르별 공연 목록과 상세(출연진·가격·시간)를 받아
archive/YYYY-MM.json 으로 저장한다. 앱은 관람 날짜의 달 파일만 읽어 공연을 찾는다.

- 지난 달 목록은 한 번 받으면 다시 받지 않는다 (archive/_state.json 에 기록).
- 상세는 관람일이 오늘에 가까운 공연부터 하루 MAX_DETAILS 건씩 채운다.
- KOPIS는 빠른 연속 호출을 막으므로 호출 사이에 최소 1초를 둔다.

환경변수
  KOPIS_SERVICE_KEY (필수)  KOPIS 서비스키 (KOPIS_API_KEY 이름도 인식)
  ARCHIVE_START            모으기 시작할 날짜 (기본 2023-01-01)
  ARCHIVE_AREAS            시도 코드, 쉼표로 (기본 11,41 = 서울, 경기)
  ARCHIVE_MAX_DETAILS      한 번에 받을 상세 수 (기본 20000)
  ARCHIVE_TIME_BUDGET_MIN  실행 시간 상한, 분 (기본 320)
  KOPIS_BASES              (시험용) API 주소 목록, 쉼표로
"""
import json
import os
import re
import sys
import time
import xml.etree.ElementTree as ET
from datetime import date, datetime, timedelta
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

KEY = (os.environ.get("KOPIS_SERVICE_KEY") or os.environ.get("KOPIS_API_KEY") or "").strip()
START = date.fromisoformat(os.environ.get("ARCHIVE_START", "2023-01-01"))
AHEAD_DAYS = 60
AREAS = [a.strip() for a in os.environ.get("ARCHIVE_AREAS", "11,41").split(",") if a.strip()]
GENRES = {"GGGA": "뮤지컬", "AAAA": "연극", "CCCA": "서양음악(클래식)"}
MAX_DETAILS = int(os.environ.get("ARCHIVE_MAX_DETAILS", "20000"))
DEADLINE = time.time() + int(os.environ.get("ARCHIVE_TIME_BUDGET_MIN", "320")) * 60
BASES = [b.strip() for b in os.environ.get("KOPIS_BASES", "https://www.kopis.or.kr/openApi/restful,http://www.kopis.or.kr/openApi/restful").split(",")]
OUT = Path(__file__).resolve().parent.parent / "archive"
STATE = OUT / "_state.json"
RELIST_DAYS = 21          # 끝난 지 이만큼 지난 달은 목록을 다시 받지 않는다
DETAIL_REFRESH_DAYS = 7   # 아직 안 끝난 공연의 상세는 이 주기로 다시 받는다
MONTHS_PER_SHOW = 12      # 긴 공연은 최대 이만큼의 달 파일에만 넣는다
USER_AGENT = "ticketbook-archive/1.0 (+https://github.com/orgio98/ticketbook)"

MIN_INTERVAL = float(os.environ.get("ARCHIVE_MIN_INTERVAL", "1.0"))
_last = 0.0
_base = BASES[0]
TODAY = date.today()


class Blocked(RuntimeError):
    pass


def _fetch(url: str) -> bytes:
    global _last
    wait = MIN_INTERVAL - (time.time() - _last)
    if wait > 0:
        time.sleep(wait)
    _last = time.time()
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/xml, text/xml"})
    try:
        with urlopen(req, timeout=20) as res:
            body = res.read()
    except HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "replace")
        except Exception:
            pass
        if "Request Blocked" in detail:
            raise Blocked("Request Blocked") from None
        raise RuntimeError(f"HTTP {e.code} {detail[:200]}") from None
    if b"Request Blocked" in body[:2000]:
        raise Blocked("Request Blocked")
    return body


def get(path: str, **params) -> ET.Element:
    """https가 안 되면 http로, 막히면 기다렸다가 간격을 늘려 다시 시도한다."""
    global _base, MIN_INTERVAL
    query = urlencode({"service": KEY, **params})
    for attempt in range(5):
        for base in [_base] + [b for b in BASES if b != _base]:
            try:
                body = _fetch(f"{base}/{path}?{query}")
                _base = base
                root = ET.fromstring(body)
                rc = root.findtext(".//returncode")
                if rc and rc.strip() not in ("00", ""):
                    raise RuntimeError(f"KOPIS 오류 {rc}: {root.findtext('.//errmsg')}")
                return root
            except Blocked:
                MIN_INTERVAL = min(6.0, MIN_INTERVAL * 1.5)
                wait = 20 * (attempt + 1)
                print(f"  차단 응답 → {wait}초 쉬고 다시 (간격 {MIN_INTERVAL:.1f}초)", flush=True)
                time.sleep(wait)
                break
            except (URLError, TimeoutError, OSError) as e:
                print(f"  {base} 연결 실패: {getattr(e, 'reason', e)}", flush=True)
                continue
        else:
            time.sleep(5)
    raise RuntimeError(f"{path} 요청이 계속 실패했습니다")


def d8(s: str) -> str:
    s = (s or "").strip().replace(".", "-")
    return s if re.match(r"^\d{4}-\d{2}-\d{2}$", s) else ""


def months_between(a: str, b: str):
    y, m = int(a[:4]), int(a[5:7])
    ey, em = int(b[:4]), int(b[5:7])
    out = []
    while (y, m) <= (ey, em) and len(out) < MONTHS_PER_SHOW:
        out.append(f"{y:04d}-{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def windows():
    """31일 제한에 맞춰 달 단위 구간을 만든다."""
    cur = date(START.year, START.month, 1)
    end = TODAY + timedelta(days=AHEAD_DAYS)
    while cur <= end:
        nxt = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
        yield cur, min(nxt - timedelta(days=1), end)
        cur = nxt


def load():
    shows = {}
    for f in sorted(OUT.glob("20*.json")):
        try:
            for s in json.loads(f.read_text("utf-8")).get("shows", []):
                old = shows.get(s["id"])
                if not old or (s.get("detail_at") or "") >= (old.get("detail_at") or ""):
                    shows[s["id"]] = s
        except Exception as e:
            print(f"  경고: {f.name} 읽기 실패: {e}")
    state = json.loads(STATE.read_text("utf-8")) if STATE.exists() else {"listed": {}}
    return shows, state


def save(shows, state):
    OUT.mkdir(exist_ok=True)
    by_month = {}
    for s in shows.values():
        if not s.get("from"):
            continue
        for ym in months_between(s["from"], s.get("to") or s["from"]):
            by_month.setdefault(ym, []).append(s)
    for ym, items in by_month.items():
        items.sort(key=lambda x: (x["from"], x["title"]))
        body = json.dumps({"month": ym, "shows": items}, ensure_ascii=False, separators=(",", ":"))
        path = OUT / f"{ym}.json"
        if not path.exists() or path.read_text("utf-8") != body:
            path.write_text(body, "utf-8")
    state["updated_at"] = datetime.now().isoformat(timespec="seconds")
    state["count"] = len(shows)
    STATE.write_text(json.dumps(state, ensure_ascii=False, indent=1), "utf-8")


def list_phase(shows, state):
    calls = 0
    for ws, we in windows():
        key = ws.strftime("%Y-%m")
        done_long_ago = (TODAY - we).days > RELIST_DAYS
        if done_long_ago and state["listed"].get(key):
            continue
        if time.time() > DEADLINE:
            print("  시간 상한 도달 — 목록 수집을 다음 실행으로 넘깁니다")
            return
        for area in AREAS:
            for code, gname in GENRES.items():
                page = 1
                while True:
                    root = get("pblprfr", stdate=ws.strftime("%Y%m%d"), eddate=we.strftime("%Y%m%d"),
                               cpage=str(page), rows="100", shcate=code, signgucode=area)
                    calls += 1
                    dbs = root.findall("db")
                    for db in dbs:
                        sid = (db.findtext("mt20id") or "").strip()
                        if not sid:
                            continue
                        s = shows.get(sid, {"id": sid})
                        s.update({
                            "title": (db.findtext("prfnm") or "").strip(),
                            "from": d8(db.findtext("prfpdfrom")),
                            "to": d8(db.findtext("prfpdto")),
                            "venue": (db.findtext("fcltynm") or "").strip(),
                            "poster": (db.findtext("poster") or "").strip(),
                            "genre": (db.findtext("genrenm") or gname).strip(),
                            "area": area,
                        })
                        shows[sid] = s
                    if len(dbs) < 100:
                        break
                    page += 1
        state["listed"][key] = TODAY.isoformat()
        print(f"  {key} 목록 완료 (누적 {len(shows)}편, 호출 {calls}회)", flush=True)


def detail_phase(shows, state):
    def need(s):
        if not s.get("detail_at"):
            return True
        if (s.get("to") or "") >= (TODAY - timedelta(days=7)).isoformat():
            return (TODAY - date.fromisoformat(s["detail_at"])).days >= DETAIL_REFRESH_DAYS
        return False

    def distance(s):
        try:
            return abs((date.fromisoformat(s["from"]) - TODAY).days)
        except Exception:
            return 99999

    todo = sorted((s for s in shows.values() if need(s)), key=distance)[:MAX_DETAILS]
    print(f"상세 받을 공연 {len(todo)}편 (전체 미완료 {sum(1 for s in shows.values() if need(s))}편)", flush=True)
    for i, s in enumerate(todo, 1):
        if time.time() > DEADLINE:
            print("  시간 상한 도달 — 나머지는 다음 실행에서 받습니다")
            break
        try:
            db = get(f"pblprfr/{s['id']}").find("db")
        except Exception as e:
            print(f"  경고: {s['id']} 상세 실패: {e}")
            continue
        if db is None:
            s["detail_at"] = TODAY.isoformat()
            continue
        t = lambda tag: (db.findtext(tag) or "").strip()
        sty = re.sub(r"\s+", " ", t("sty"))
        if re.search(r"\[(?:PROGRAM|Program|프로그램|공연\s*프로그램|연주\s*곡목|곡목|연주곡)\]", sty):
            s["story"] = sty[:2000]   # 곡목이 적힌 소개문만 저장 (앱이 프로그램을 뽑아 씀)
        s.update({
            "cast": t("prfcast"), "crew": t("prfcrew"), "price": t("pcseguidance"),
            "times": t("dtguidance"), "poster": t("poster") or s.get("poster", ""),
            "detail_at": TODAY.isoformat(),
        })
        if i % 200 == 0:
            save(shows, state)
            print(f"  상세 {i}/{len(todo)} 저장", flush=True)


def main():
    if not KEY:
        print("오류: KOPIS_SERVICE_KEY 비밀값이 없습니다. 저장소 Settings → Secrets and variables → Actions 에 추가해 주세요.")
        sys.exit(1)
    shows, state = load()
    print(f"기존 아카이브 {len(shows)}편 · 지역 {AREAS} · {START} 부터")
    try:
        list_phase(shows, state)
        save(shows, state)
        detail_phase(shows, state)
    finally:
        save(shows, state)
    print(f"완료: {len(shows)}편")


if __name__ == "__main__":
    main()
