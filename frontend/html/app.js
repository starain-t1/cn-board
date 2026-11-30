// CN Board 프론트엔드 (Vanilla JS)
// 모든 API 호출은 같은 도메인의 /api/* 로 보내고, nginx 가 backend-svc 로 프록시한다.

const API = "/api/posts";
const $ = (id) => document.getElementById(id);

let currentPost = null;   // 상세/수정 중인 게시글

function show(view) {
  for (const v of ["view-list", "view-detail", "view-form"]) {
    $(v).classList.toggle("hidden", v !== view);
  }
}

function flash(text, ok = false) {
  const m = $("msg");
  m.textContent = text;
  m.classList.toggle("ok", ok);
  m.classList.remove("hidden");
  clearTimeout(flash.t);
  flash.t = setTimeout(() => m.classList.add("hidden"), 2500);
}

function fmt(iso) {
  return new Date(iso).toLocaleString("ko-KR", { dateStyle: "short", timeStyle: "short" });
}

async function request(url, options = {}) {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(body.error || `요청 실패 (${res.status})`);
  return body;
}

// ---------------- 목록 (Read)
async function loadList() {
  show("view-list");
  try {
    const posts = await request(API);
    const tbody = $("post-rows");
    tbody.replaceChildren();
    for (const p of posts) {
      const tr = document.createElement("tr");
      // textContent 사용 → XSS 방지
      for (const val of [p.id, p.title, p.author, fmt(p.created_at)]) {
        const td = document.createElement("td");
        td.textContent = val;
        tr.appendChild(td);
      }
      tr.addEventListener("click", () => openDetail(p.id));
      tbody.appendChild(tr);
    }
    $("count").textContent = `게시글 ${posts.length}개`;
    $("empty").classList.toggle("hidden", posts.length > 0);
  } catch (e) {
    flash(e.message);
  }
}

// ---------------- 상세 (Read)
async function openDetail(id) {
  try {
    currentPost = await request(`${API}/${id}`);
    $("d-title").textContent = currentPost.title;
    const edited = currentPost.updated_at !== currentPost.created_at
      ? ` · 수정 ${fmt(currentPost.updated_at)}` : "";
    $("d-meta").textContent =
      `#${currentPost.id} · ${currentPost.author} · ${fmt(currentPost.created_at)}${edited}`;
    $("d-content").textContent = currentPost.content;
    show("view-detail");
  } catch (e) {
    flash(e.message);
  }
}

// ---------------- 작성/수정 폼
function openForm(post = null) {
  currentPost = post;
  $("f-heading").textContent = post ? "글 수정" : "글쓰기";
  $("btn-submit").textContent = post ? "수정 완료" : "등록";
  $("f-title").value = post ? post.title : "";
  $("f-content").value = post ? post.content : "";
  $("f-author").value = "";
  $("f-author-wrap").classList.toggle("hidden", !!post);  // 수정 시 작성자 변경 불가
  show("view-form");
  $("f-title").focus();
}

$("post-form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const payload = {
    title: $("f-title").value,
    content: $("f-content").value,
    author: $("f-author").value,
  };
  try {
    if (currentPost) {
      // Update
      const updated = await request(`${API}/${currentPost.id}`, {
        method: "PUT", body: JSON.stringify(payload),
      });
      flash("수정되었습니다.", true);
      openDetail(updated.id);
    } else {
      // Create
      await request(API, { method: "POST", body: JSON.stringify(payload) });
      flash("등록되었습니다.", true);
      loadList();
    }
  } catch (e) {
    flash(e.message);
  }
});

// ---------------- 삭제 (Delete)
$("btn-delete").addEventListener("click", async () => {
  if (!currentPost || !confirm(`"${currentPost.title}" 글을 삭제할까요?`)) return;
  try {
    await request(`${API}/${currentPost.id}`, { method: "DELETE" });
    flash("삭제되었습니다.", true);
    loadList();
  } catch (e) {
    flash(e.message);
  }
});

$("btn-new").addEventListener("click", () => openForm());
$("btn-edit").addEventListener("click", () => openForm(currentPost));
$("btn-back").addEventListener("click", loadList);
$("btn-cancel").addEventListener("click", () =>
  currentPost ? openDetail(currentPost.id) : loadList());

// ---------------- 버전 표시 (CI/CD 시연용)
async function loadVersions() {
  try {
    const fe = await fetch("/version.txt", { cache: "no-store" });
    $("fe-ver").textContent = fe.ok ? (await fe.text()).trim() : "unknown";
  } catch { $("fe-ver").textContent = "unknown"; }
  try {
    const res = await fetch("/api/health", { cache: "no-store" });
    const h = await res.json();
    $("be-ver").textContent = h.version;
    $("db-state").textContent = h.db;
  } catch { $("be-ver").textContent = "연결 실패"; }
}

loadList();
loadVersions();
