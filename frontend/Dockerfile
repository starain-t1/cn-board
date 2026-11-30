# ---- Frontend: nginx 정적 서버 + /api 리버스 프록시 ----
FROM nginx:1.25-alpine

# 기본 설정 교체
COPY default.conf /etc/nginx/conf.d/default.conf

# 정적 파일 복사
COPY html/ /usr/share/nginx/html/

# CI에서 git 커밋 해시를 넣어줌 → 화면 하단에 표시
ARG APP_VERSION=dev
RUN echo "${APP_VERSION}" > /usr/share/nginx/html/version.txt

EXPOSE 80
