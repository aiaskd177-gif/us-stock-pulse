# 밖에서도 폰으로 24시간 보는 무료 배포 가이드 (Render + GitHub)

PC를 꺼놓아도 스마트폰(5G/LTE)과 PC 어디서나 접속할 수 있도록 **무료 클라우드(Render)**에 올리는 방법입니다.
Git을 설치하지 않아도 **웹 브라우저만으로 5~10분**이면 끝납니다!

---

## 1단계: GitHub에 업로드하기 (무료)

1. https://github.com 접속 후 로그인 (계정이 없다면 무료 가입).
2. 우측 상단 **`+` → `New repository`** 클릭.
3. Repository name에 `us-stock-pulse` 입력 → **Public** 또는 **Private** 선택 → **`Create repository`** 클릭.
4. 생성된 화면 중간의 **`uploading an existing file`** 파란 글씨 클릭.
5. 내 PC의 아래 **배포 전용 폴더**를 열어 안에 있는 **모든 파일과 폴더**를 브라우저 화면에 드래그 앤 드롭합니다:
   - 폴더 위치: `C:\Users\askd1\.gemini\antigravity\scratch\us-stock-pulse-upload`
   - *(주의: `.venv` 폴더가 빠져 있어 가볍고 안전하게 바로 올라갑니다!)*
6. 아래쪽 초록색 **`Commit changes`** 버튼 클릭!

---

## 2단계: Render 무료 서버에 연결하기

1. https://render.com 접속 → **`Get Started for Free`** → **GitHub 계정으로 로그인**.
2. 대시보드 우측 상단 **`New +` → `Blueprint`** 클릭.
3. 방금 만든 `us-stock-pulse` 저장소 선택 → **`Connect`** 클릭.
4. Blueprint 이름 입력(예: `us-stock-pulse`) 후 **`Apply`** 클릭!
   - `render.yaml`이 이미 들어 있어서 빌드 명령어나 설정을 따로 입력할 필요가 없습니다.
   - 환경변수 입력칸(`GEMINI_API_KEY`, `DISCORD_WEBHOOK_URL` 등)은 비워두고 넘어가도 되고, 나중에 언제든 추가할 수 있습니다.
5. 2~3분 기다리면 상단에 **`https://us-stock-pulse-xxxx.onrender.com`** 같은 나만의 주소가 생깁니다!

> 💡 **참고:** Render 무료 플랜은 15분 이상 아무도 접속하지 않으면 절전 상태가 되어, 오랜만에 열 때 처음 20~30초 정도 로딩될 수 있습니다.

---

## 3단계: 스마트폰 홈 화면에 앱처럼 추가하기

* **아이폰(Safari):** 위 `https://...onrender.com` 주소 접속 → 하단 **공유 버튼(□↑)** → **홈 화면에 추가**
* **안드로이드(Chrome):** 위 주소 접속 → 우측 상단 **`⋮`** → **홈 화면에 추가 / 앱 설치**

---

## 4단계 (선택): PC를 꺼놔도 매일 자동 Discord·Telegram 알림 받기

Render 무료 플랜이 절전 중이어도, **GitHub Actions(완전 무료)**가 평일 미국장 개장 전(밤 10시)과 마감 후(아침 7시)에 자동으로 한국어 AI 브리핑을 보내 줍니다!

1. GitHub의 `us-stock-pulse` 저장소 상단 **`Settings`** → 왼쪽 **`Secrets and variables` → `Actions`** 클릭.
2. **`New repository secret`**을 눌러 아래 항목을 추가합니다:
   * `DISCORD_WEBHOOK_URL` : 내 Discord 웹후크 URL (가장 추천!)
   * *(선택)* `WATCHLIST` : 알림 받을 종목 (예: `NVDA,TSLA,AAPL,PLTR`)
   * *(선택)* `GEMINI_API_KEY` : 무료 Gemini API 키
3. 저장소 상단 **`Actions`** 탭 → **`US Stock Pulse 24/7 Free Alerts`** → **`Run workflow`**를 눌러 바로 테스트해 볼 수 있습니다!
