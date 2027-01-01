const statusEl = document.getElementById("server-status");

function setStatus(message, state) {
  if (!statusEl) {
    return;
  }
  statusEl.textContent = message;
  statusEl.classList.remove("is-ok", "is-error");
  if (state) {
    statusEl.classList.add(state);
  }
}

async function checkServer() {
  try {
    const response = await fetch("/api/ping");
    if (!response.ok) {
      throw new Error("서버 응답이 올바르지 않습니다.");
    }
    const data = await response.json();
    if (data.status === "ok") {
      setStatus("서버 연결 상태: 정상", "is-ok");
      return;
    }
    throw new Error("상태 값이 예상과 다릅니다.");
  } catch (error) {
    setStatus("서버에 연결하지 못했습니다. 로컬 서버가 실행 중인지 확인해 주세요.", "is-error");
  }
}

checkServer();
