# US Stock Pulse

무료 데이터 소스만으로 특정 미국 주식의 **최신 뉴스, X·SNS 루머/커뮤니티 반응, 월가 애널리스트 평가 변경**을 모아 **한국어 AI 요약 + 원문 보기 링크**로 보여주고, **Discord / Telegram / Slack**으로 알림을 받을 수 있는 반응형 웹앱(PC·모바일 지원)입니다.

## 실행 방법

1. `run.bat` 더블 클릭 (또는 터미널에서 실행):
   ```powershell
   .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000
   ```
2. PC 브라우저에서 `http://localhost:8000` 접속
3. 스마트폰에서는 PC와 같은 Wi-Fi에 연결 후, 웹앱 우측 상단 **⚙️ 설정**에 표시되는 `http://192.168.x.x:8000` 주소로 접속 (iPhone Safari `홈 화면에 추가` / Android Chrome `앱 설치` 지원)

## 무료 데이터 소스
- **Yahoo Finance**: 실시간 시세, 1개월 차트, 뉴스, 월가 애널리스트 목표주가·등급 변경
- **Google News RSS**: 최신 종목 뉴스, SNS·루머 보도, 애널리스트 리포트 기사
- **Reddit / Stocktwits**: 미국 개인투자자 커뮤니티 여론 및 루머

## 알림 추천 앱
- **Discord (가장 추천)**: 완전 무료, 웹후크 URL 복사만으로 10초 만에 연동, PC·모바일 푸시 알림과 깔끔한 카드 UI 지원
- **Telegram**: 모바일 메신저로 바로 수신
- **Slack**: 업무 중 채널에서 확인
