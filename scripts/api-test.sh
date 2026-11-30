#!/usr/bin/env bash
# curl 로 CRUD API 를 순서대로 호출해보는 스크립트
#   사용법: ./scripts/api-test.sh [BASE_URL]
#   예)    ./scripts/api-test.sh http://10.0.2.20      (인그레스 EXTERNAL-IP)
#          ./scripts/api-test.sh http://10.0.2.4:30080 (NodePort)
BASE=${1:-http://10.0.2.4:30080}
H='Content-Type: application/json'

echo "## 1. 헬스체크";        curl -s "$BASE/api/health"; echo
echo "## 2. 작성 (Create)";   ID=$(curl -s -X POST -H "$H" "$BASE/api/posts" \
  -d '{"title":"curl 테스트","content":"API로 작성한 글","author":"재형"}' | sed -E 's/.*"id": ?([0-9]+).*/\1/')
echo "생성된 id=$ID"
echo "## 3. 목록 (Read)";     curl -s "$BASE/api/posts"; echo
echo "## 4. 수정 (Update)";   curl -s -X PUT -H "$H" "$BASE/api/posts/$ID" \
  -d '{"title":"curl 테스트(수정됨)","content":"수정한 내용"}'; echo
echo "## 5. 삭제 (Delete)";   curl -s -X DELETE "$BASE/api/posts/$ID"; echo
