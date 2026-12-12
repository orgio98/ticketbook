# 나의 티켓북

클래식·뮤지컬·연극·전시 관람 기록을 잡지 같은 앨범으로 모으는 웹앱입니다.
GitHub Pages에 올려 아이폰·아이패드 사파리에서 홈 화면 앱으로 씁니다.
기록과 사진은 **비공개 저장소**(`ticketbook-data`)에 저장되어 두 기기가 같은 티켓북을 봅니다.

## 파일

| 파일 | 역할 |
| --- | --- |
| `index.html` | 앱 전체 (화면, 저장, 동기화, 자동 인식) |
| `manifest.webmanifest` | 홈 화면 앱 이름·아이콘 |
| `sw.js` | 오프라인에서도 열리게 하는 서비스 워커 |
| `icons/` | 앱 아이콘 |
| `scripts/build_archive.py`, `.github/workflows/archive.yml` | 지난 공연 아카이브를 매일 모으는 GitHub Actions |
| `worker.js` | 공연 정보(KOPIS) 중계 서버 코드 — Cloudflare에 붙여 넣는 용도 |

## 설치 (한 번만)

1. **앱 저장소**: GitHub에서 공개 저장소 `ticketbook`을 만들고 이 폴더의 파일을 모두 올립니다 (`icons` 폴더 포함).
2. **Pages 켜기**: 저장소 Settings → Pages → Branch `main`, 폴더 `/ (root)` → Save.
   1~2분 뒤 `https://<아이디>.github.io/ticketbook/` 에서 열립니다.
3. **데이터 저장소**: 비공개 저장소 `ticketbook-data`를 만듭니다 (README 하나 넣어 만들어도 됩니다).
4. **토큰**: GitHub Settings → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token
   - Repository access: **Only select repositories** → `ticketbook-data`
   - Permissions → Repository permissions → **Contents: Read and write**
   - 만료일은 원하는 만큼 (만료되면 새로 만들어 다시 넣으면 됩니다)
5. **연결**: 아이폰 사파리에서 앱 주소를 열고 ⚙ 설정 → GitHub 아이디, `ticketbook-data`, 토큰 입력 → "연결하고 동기화".
   아이패드에서도 같은 정보를 넣습니다.
6. **홈 화면에 추가**: 아이폰은 사파리 공유 버튼 → "홈 화면에 추가". 갤럭시는 크롬 ⋮ → "홈 화면에 추가"(또는 "앱 설치"), 삼성 인터넷 ≡ → "현재 페이지 추가" → "홈 화면".

## 공연 정보 자동 채우기

기록 화면에서 공연명(또는 날짜와 공연장)을 적고 **공연 정보 불러오기**를 누르면 출연진·공연장·시간·포스터를 채웁니다.

### 기본: 내 공연 데이터 (설정 필요 없음)
같은 `orgio98.github.io`에 있는 두 앱이 KOPIS 키로 매일 모아 두는 JSON을 그대로 읽습니다.
- `musical-scheduler` → `data/musicals.json`(뮤지컬), `data/casts.json`(회차별 캐스팅)
- `classic-performance-schedule` → `data/performances.json`, `data/venue_schedules.json`(클래식)

회차별 캐스팅이 있는 작품은 날짜와 시작 시간에 맞춰 **배역·배우가 캐스팅 보드에 바로 채워집니다.**
이 데이터에는 지금 공연 중이거나 예정인 공연만 있고, 지난 공연은 아래 아카이브에서 찾습니다.

### 지난 공연: 아카이브 (GitHub Actions, 처음 한 번 설정)
`.github/workflows/archive.yml`이 매일 03:40에 KOPIS에서 **2023년 이후 서울·경기의 뮤지컬·연극·클래식** 공연을 모아
`archive/YYYY-MM.json`에 쌓습니다. 앱은 관람 날짜의 달 파일만 읽어서 지난 공연도 찾습니다.

1. `ticketbook` 저장소 → Settings → Secrets and variables → Actions → **New repository secret**
   - Name: `KOPIS_SERVICE_KEY`, Secret: musical-scheduler에 넣은 것과 같은 KOPIS 키
2. Actions 탭 → "지난 공연 아카이브" → **Run workflow** (처음 한 번 손으로 실행)
3. 첫 실행에서 목록 전체와 최근 공연 상세(출연진)를 받고, 나머지 상세는 매일 이어서 받습니다.
   KOPIS가 빠른 요청을 막기 때문에 1초 간격으로 받아서, 전부 채워지기까지 며칠 걸릴 수 있어요.
   관람일이 오늘에 가까운 공연부터 채웁니다.

범위를 바꾸려면 워크플로의 `env`에 `ARCHIVE_START`(예: 2024-01-01), `ARCHIVE_AREAS`(예: 11,41,26 — 서울·경기·부산)를 넣으세요.

### 선택: KOPIS 중계 서버 (아카이브 밖의 공연)
아카이브 지역·기간 밖의 공연까지 찾고 싶을 때만 필요합니다.
1. dash.cloudflare.com → Workers & Pages → Create → Hello World → 이름 `ticketbook-kopis` → Deploy
2. Edit code → `worker.js` 내용을 붙여 넣고 Deploy
3. Settings → Variables and Secrets → `KOPIS_KEY`(Secret)에 기존 KOPIS 키를 넣기 (다른 두 앱과 같은 키를 써도 됩니다)
4. 앱 ⚙ 설정 → 공연 정보 → Worker 주소 입력 → "저장하고 확인"

### 한계
- KOPIS에는 곡목이 없어 클래식 프로그램은 직접 적어야 합니다.
- 회차별 캐스팅은 musical-scheduler가 모으는 작품에만 있습니다. 나머지는 전체 출연진이 버튼으로 나오니, 본 배우를 눌러 추가하세요.
- 전시는 KOPIS에 없습니다.

## 데이터가 저장되는 모습

```
ticketbook-data/
├─ data/tickets.json          ← 모든 기록 (JSON)
└─ media/<기록ID>/<사진ID>.jpg ← 티켓·커튼콜·프로그램북 사진
```

- 앱은 먼저 기기 안에 저장하고, 인터넷이 되면 저장소와 맞춥니다. 오프라인에서도 기록할 수 있어요.
- 두 기기에서 같은 기록을 고치면 나중에 저장한 쪽이 남습니다.
- 사진은 긴 변 1400px JPEG로 줄여 올립니다.
- 설정 → 백업에서 JSON으로 내보내 엑셀·구글 시트에서 열 수 있습니다.

## 자동 인식

- **티켓 사진으로 채우기**: 사진 속 글자를 읽어(Tesseract.js, 처음 한 번 수 MB를 내려받음) 날짜·시간·공연장·좌석·가격·예매처·제목을 채웁니다.
- **예매 문자·메일 붙여넣기**: 예매 확인 문자나 메일을 붙여 넣으면 같은 방식으로 채웁니다. 사진보다 정확합니다.
- 아이폰 사진 앱에서 티켓 글자를 길게 눌러 복사(라이브 텍스트)한 뒤 붙여 넣는 방법도 잘 맞습니다.
- 자동으로 채운 칸은 금색으로 표시되니 저장 전에 확인하세요.

## 보안 메모

토큰은 각 기기의 사파리 저장소에만 보관되고 GitHub 외의 곳으로 보내지지 않습니다.
토큰 권한을 `ticketbook-data` 한 저장소로 제한해 두면, 토큰이 새더라도 다른 저장소에는 영향이 없습니다.
