# CN Board — 클라우드 네이티브 게시판 (최종 프로젝트)

프론트엔드 / 백엔드 / DB 를 각각 독립된 컨테이너와 Kubernetes Deployment 로 배포하고,
**GitHub Actions(CI) + ArgoCD(CD)** 로 `main` 브랜치 push 시 자동 빌드·배포되는 게시판 서비스입니다.

| 평가 항목 | 구현 내용 |
|---|---|
| 게시판 (70) | 목록 / 상세 / 작성 / 수정 / 삭제 (Flask REST API + PostgreSQL) |
| CI/CD (30) | `main` push → 테스트 → 이미지 빌드·Docker Hub 푸시 → k8s 매니페스트 태그 갱신 → ArgoCD 자동 Sync |

---

## 0. 전체 구조

```
                          ┌──────────────── myserver01 (k8s 단일 노드) ────────────────┐
 브라우저                  │                                                            │
 127.0.0.1:80 ──(VBox 포트포워딩)──▶ nginx ingress (EXTERNAL-IP 10.0.2.20, metallb)    │
                          │        │ /                                                 │
                          │        ▼                                                   │
                          │   frontend-svc ──▶ frontend 파드 x2 (nginx: HTML/JS)       │
                          │                        │ /api/*  (리버스 프록시)            │
                          │                        ▼                                   │
                          │   backend-svc  ──▶ backend 파드 x2 (Flask + gunicorn)      │
                          │                        │                                   │
                          │                        ▼                                   │
                          │   postgres-svc ──▶ postgres 파드 ──▶ PVC ──▶ PV(hostPath)  │
                          └────────────────────────────────────────────────────────────┘

 git push (main) ──▶ GitHub Actions ──▶ Docker Hub (starain01/board-*:<커밋해시>)
                          │
                          └─▶ k8s/*.yaml 이미지 태그 수정 커밋 ──▶ ArgoCD 감지 ──▶ 클러스터 자동 반영
```

```
cn-board/
├── backend/            Flask API (app.py, requirements.txt, Dockerfile)
├── frontend/           nginx + 정적 페이지 (html/, default.conf, Dockerfile)
├── k8s/                ArgoCD 가 바라보는 매니페스트 (namespace, postgres, backend, frontend, ingress)
├── argocd/             ArgoCD Application 정의
├── .github/workflows/  CI 워크플로 (ci.yml)
├── scripts/            시연용 스크립트 (status.sh, api-test.sh)
└── docker-compose.yml  쿠버네티스 올리기 전 로컬 테스트용
```

---

## 1. 사전 확인 (myserver01)

9주차까지 실습한 환경(인그레스 컨트롤러 + metallb)이 살아 있는지 확인합니다.

```bash
kubectl get nodes                         # myserver01 Ready
kubectl get svc -n mynginx                # nginx-ingress-controller 의 EXTERNAL-IP (예: 10.0.2.20)
kubectl get ingressclass                  # NAME 이 nginx 인지 확인 (다르면 k8s/40-ingress.yaml 수정)
kubectl get all -n mymetallb              # speaker / controller Running
```

> 단일 노드에서 파드가 계속 `Pending` 이면 control-plane taint 때문일 수 있습니다.
> `kubectl describe node myserver01 | grep Taints` 로 확인 후 필요하면
> `kubectl taint nodes myserver01 node-role.kubernetes.io/control-plane:NoSchedule-`

---

## 2. GitHub 저장소 만들기 + 시크릿 등록

### 2-1. 저장소 생성
1. https://github.com/new → Repository name: **`cn-board`**, **Public**, README 추가 체크 **해제** → Create
2. 저장소 **Settings → Actions → General → Workflow permissions** → **Read and write permissions** 선택 → Save
   (CI 가 k8s 매니페스트를 수정해서 다시 push 해야 하므로 필요)

### 2-2. Docker Hub 토큰 → GitHub Secrets
1. https://hub.docker.com → 우측 상단 프로필 → **Account settings → Personal access tokens → Generate new token**
   - Access permissions: **Read & Write** → 생성된 토큰 복사 (한 번만 보임)
2. GitHub 저장소 **Settings → Secrets and variables → Actions → New repository secret** 두 개 등록

| Name | Value |
|---|---|
| `DOCKERHUB_USERNAME` | `starain01` |
| `DOCKERHUB_TOKEN` | 위에서 복사한 토큰 |

> ⚠️ 시크릿을 **먼저** 등록하고 3단계에서 push 해야 첫 빌드가 성공합니다.
> 순서가 바뀌었으면 Actions 탭에서 실패한 워크플로를 **Re-run** 하면 됩니다.

---

## 3. 코드 push → 첫 CI 실행

zip 을 myserver01 로 옮겨서 진행합니다 (예: `~/work/final`).

```bash
mkdir -p ~/work/final && cd ~/work/final
unzip cn-board.zip && cd cn-board

git init
git branch -M main
git add .
git commit -m "init: cn-board"
git remote add origin https://github.com/starain-t1/cn-board.git
git push -u origin main
```

> push 할 때 비밀번호 자리에 **GitHub Personal Access Token** 을 입력해야 합니다.
> GitHub → Settings → Developer settings → Personal access tokens → Tokens (classic) →
> 권한 **`repo` + `workflow`** 체크 (`.github/workflows/` 파일을 올리려면 `workflow` 권한이 꼭 필요).

push 후 확인할 것:
1. GitHub **Actions** 탭 → `CI - build & push` 워크플로 초록색 ✔ (1~3분)
2. Docker Hub 에 `starain01/board-backend`, `starain01/board-frontend` 이미지와 커밋 해시 태그 생성
3. 저장소에 `github-actions[bot]` 의 `deploy: image tag xxxxxxx [skip ci]` 커밋 생성
   → 로컬도 최신으로: `git pull`

---

## 4. ArgoCD 설치 (myserver01)

```bash
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/stable/manifests/install.yaml

# 모든 파드가 Running 될 때까지 대기 (노트북 사양에 따라 3~5분)
kubectl get pods -n argocd -w
```

### 4-1. ArgoCD 웹 UI 접속
metallb 가 있으니 9주차 실습처럼 LoadBalancer 로 노출합니다.

```bash
kubectl patch svc argocd-server -n argocd -p '{"spec": {"type": "LoadBalancer"}}'
kubectl get svc argocd-server -n argocd     # EXTERNAL-IP 확인 (예: 10.0.2.21)
```

VirtualBox **NAT 네트워크 → 포트 포워딩** 에 규칙 추가:
호스트 IP `127.0.0.1`, 호스트 포트 `8443` → 게스트 IP `10.0.2.21`, 게스트 포트 `443`

브라우저에서 `https://127.0.0.1:8443` (인증서 경고 → 고급 → 계속)

```bash
# 초기 admin 비밀번호
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath="{.data.password}" | base64 -d; echo
```
ID `admin` / 위 비밀번호로 로그인

> 대안: `kubectl port-forward svc/argocd-server -n argocd 8080:443 --address 0.0.0.0`
> (터미널을 켜 둬야 함, 포트포워딩은 `127.0.0.1:8080 → 10.0.2.4:8080`)

### 4-2. (선택) 시연용으로 Git 감지 주기 줄이기
ArgoCD 는 기본적으로 약 3분마다 Git 을 확인합니다. 시연 때 기다리기 싫으면 60초로 줄입니다.

```bash
kubectl patch configmap argocd-cm -n argocd --type merge \
  -p '{"data":{"timeout.reconciliation":"60s"}}'
kubectl rollout restart statefulset argocd-application-controller -n argocd
```
(또는 시연 중 UI 에서 **REFRESH** 버튼을 누르면 즉시 확인)

---

## 5. ArgoCD 에 애플리케이션 등록 → 자동 배포

```bash
cd ~/work/final/cn-board
kubectl apply -f argocd/application.yaml

kubectl get application -n argocd           # SYNC STATUS: Synced / HEALTH: Healthy
kubectl get all -n board
```

ArgoCD UI 에서 `cn-board` 카드를 누르면 Deployment → ReplicaSet → Pod 트리가 보입니다.

> 이 시점부터는 **`kubectl apply -f k8s/` 를 직접 하지 않습니다.** 클러스터 상태는 Git 이 결정합니다.
> (직접 바꿔도 `selfHeal` 때문에 Git 상태로 되돌아감 → 이것도 시연 포인트)

---

## 6. 게시판 접속

| 방법 | VirtualBox 포트 포워딩 | 브라우저 |
|---|---|---|
| **인그레스 (기본)** | `127.0.0.1:80` → `10.0.2.20:80` (9주차에 설정했으면 그대로) | `http://127.0.0.1` |
| NodePort (예비) | `127.0.0.1:30080` → `10.0.2.4:30080` | `http://127.0.0.1:30080` |

화면 하단에 `frontend <커밋해시> · backend <커밋해시> · DB ok` 가 보이면 정상입니다.

터미널 확인:
```bash
./scripts/api-test.sh http://10.0.2.20    # curl 로 CRUD 전부 호출
./scripts/status.sh                       # 파드/서비스/PV/인그레스/DB 내용/ArgoCD 상태
```

---

## 7. CI/CD 동작 시연 (코드 수정 → 자동 배포)

```bash
# 예: 사이트 제목 변경
sed -i 's#<h1 id="site-title">CN Board</h1>#<h1 id="site-title">CN Board v2 🚀</h1>#' frontend/html/index.html

git add . && git commit -m "feat: 제목 변경" && git push
```

1. GitHub Actions: test → build-and-push 진행 (화면 녹화)
2. bot 커밋으로 `k8s/*.yaml` 의 이미지 태그가 새 해시로 바뀜
3. ArgoCD: `OutOfSync` → 자동 Sync → 새 ReplicaSet 생성 (REFRESH 누르면 바로)
4. `kubectl get pods -n board -w` 로 롤링 업데이트 확인 (기존 파드 Terminating, 새 파드 Running)
5. 브라우저 새로고침 → 제목 변경 + 하단 버전 해시 변경
6. 기존 게시글은 PV 에 있으므로 그대로 유지됨

롤백 시연(선택): `git revert HEAD && git push` → 같은 흐름으로 이전 버전 복귀

---

## 8. 5분 시연 시나리오

| 시간 | 내용 |
|---|---|
| 0:00–0:40 | 아키텍처 그림 + 저장소 구조 설명 |
| 0:40–1:40 | 브라우저에서 CRUD: 글 작성 → 목록 → 상세 → 수정 → 삭제 |
| 1:40–2:30 | `./scripts/status.sh` : 파드/서비스/PV/인그레스 + **DB 직접 조회로 데이터 저장 확인** |
| 2:30–4:30 | 코드 수정 → push → Actions → Docker Hub → ArgoCD Sync → 롤링 업데이트 → 화면 변경 |
| 4:30–5:00 | selfHeal 시연 (`kubectl scale deploy frontend -n board --replicas=1` → ArgoCD 가 2로 복구) 또는 마무리 |

> 빌드 대기 시간이 있으므로 영상은 **미리 녹화해 두고 대기 구간을 잘라내는 것**을 추천합니다.

---

## 9. 트러블슈팅

| 증상 | 원인 / 해결 |
|---|---|
| backend/frontend `ImagePullBackOff` | CI 가 아직 이미지를 안 올림 → Actions 성공 여부, Docker Hub 이미지 확인 |
| Actions 의 `git push` 단계 403 | 2-1 의 Workflow permissions 를 Read and write 로 |
| Actions 의 로그인 단계 실패 | `DOCKERHUB_USERNAME` / `DOCKERHUB_TOKEN` 시크릿 이름·값 확인 |
| postgres 파드 `Pending` | `kubectl describe pvc -n board` → PV 바인딩 확인, taint 확인(1단계) |
| backend `CrashLoopBackOff` | `kubectl logs -n board deploy/backend` → DB 연결 재시도 로그 확인 |
| 인그레스 404 | `kubectl get ingressclass` 이름과 `40-ingress.yaml` 의 `ingressClassName` 일치 여부 |
| ArgoCD `Unknown` / repo 에러 | 저장소가 Public 인지, `application.yaml` 의 repoURL 오타 확인 |
| 노트북이 버벅임 | ArgoCD 가 메모리를 꽤 씀 → 이전 실습 리소스 정리, `k8s/20,30` 의 `replicas` 를 1로 줄여 push |
| DB 초기화하고 싶음 | ArgoCD 앱 삭제 후 `sudo rm -rf /data/board-postgres` → 다시 등록 |

---

## 10. 제한사항 (보고서용)

- **단일 노드 클러스터**: 노트북 사양 문제로 myserver01 한 대에서 control-plane 과 워크로드를 함께 실행 → 노드 장애 시 전체 서비스 중단
- **hostPath PV**: 데이터가 특정 노드 디스크에 묶임. 다중 노드라면 NFS(7주차) 나 동적 프로비저너 필요
- **PostgreSQL 단일 인스턴스**: 복제/백업 없음, Deployment + `Recreate` 전략이라 업데이트 중 잠깐 DB 중단
- **Secret 평문 커밋**: 실습 편의상 DB 비밀번호를 Git 에 포함 → 실제로는 Sealed Secrets / External Secrets 필요
- **CI 가 Git 에 커밋**: 이미지 태그 갱신을 같은 저장소에 bot 커밋으로 처리 → 실무에선 매니페스트 전용 저장소 분리 또는 ArgoCD Image Updater 사용
- **ArgoCD 폴링 방식**: 로컬 VM 이라 GitHub Webhook 을 받을 수 없어 주기적 polling (기본 약 3분 지연)
- **HTTP 만 지원**: TLS 미적용, 인증/권한 없음 (누구나 수정·삭제 가능)
- **amd64 이미지만 빌드**: ARM VM 에서는 `build-push-action` 에 `platforms: linux/amd64,linux/arm64` 추가 필요
