#!/usr/bin/env bash
# 시연용: 쿠버네티스 / DB / ArgoCD 상태를 한 번에 출력
#   사용법: ./scripts/status.sh
NS=board

line() { printf '\n\033[1;34m==== %s ====\033[0m\n' "$1"; }

line "노드"
kubectl get nodes -o wide

line "board 네임스페이스 전체 리소스"
kubectl get all -n "$NS" -o wide

line "PV / PVC"
kubectl get pv pv-board-postgres
kubectl get pvc -n "$NS"

line "인그레스"
kubectl get ingress -n "$NS"

line "현재 배포된 이미지 태그"
kubectl get deploy -n "$NS" \
  -o custom-columns='DEPLOYMENT:.metadata.name,IMAGE:.spec.template.spec.containers[0].image'

line "DB 에 저장된 게시글 (PostgreSQL 직접 조회)"
kubectl exec -n "$NS" deploy/postgres -- \
  psql -U board -d board -c "SELECT id, title, author, created_at FROM posts ORDER BY id;"

line "ArgoCD Application 상태"
kubectl get application cn-board -n argocd \
  -o custom-columns='NAME:.metadata.name,SYNC:.status.sync.status,HEALTH:.status.health.status,REVISION:.status.sync.revision' \
  2>/dev/null || echo "(ArgoCD 미설치)"
