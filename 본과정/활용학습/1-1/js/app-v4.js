const statusEl = document.getElementById("server-status");
const form = document.getElementById("trip-form");
const area = document.getElementById("area");
const sigungu = document.getElementById("sigungu");
const regionNote = document.getElementById("region-note");
const retry = document.getElementById("reload-regions");
const searchStatus = document.getElementById("search-status");
const searchButton = document.getElementById("search-button");
const results = document.getElementById("results");
const list = document.getElementById("place-list");
let regionRequest = 0;
let currentToken = null;
let busy = false;
const mood = document.getElementById("mood");
const analyzeButton = document.getElementById("analyze-button");
const analyzeStatus = document.getElementById("analyze-status");
const resultTone = document.getElementById("result-tone");
const regenerate = document.getElementById("regenerate");
const reasonStatus = document.getElementById("reason-status");
const voiceButton = document.getElementById("voice-button");

async function checkServer() {
  try {
    const response = await fetch("/api/ping");
    if (!response.ok || (await response.json()).status !== "ok") throw Error();
    statusEl.textContent = "서버 연결 상태: 정상 · 검색 기능 준비 완료";
    statusEl.className = "server-status is-ok";
  } catch {
    statusEl.textContent = "서버에 연결하지 못했습니다.";
    statusEl.className = "server-status is-error";
  }
}

function fillOptions(select, label, rows = []) {
  select.replaceChildren(new Option(label, ""));
  for (const item of rows) select.add(new Option(item.name, item.code));
}

async function loadAreas() {
  area.disabled = true;
  sigungu.disabled = true;
  fillOptions(sigungu, "전체");
  fillOptions(area, "지역 불러오는 중…");
  retry.hidden = true;
  regionNote.textContent = "";
  ++regionRequest;
  try {
    const res = await fetch("/api/regions");
    if (!res.ok) throw Error();
    const data = await res.json();
    if (!data.regions?.length) throw Error();
    fillOptions(area, "전국 / 자동 추천", [{name:"전국 (직접 선택)",code:"all"}, ...data.regions]);
    area.disabled = false;
  } catch {
    fillOptions(area, "전국 / 자동 추천", [{name:"전국 (직접 선택)",code:"all"}]);
    area.disabled = false;
    retry.hidden = false;
    regionNote.textContent = "지역 정보를 불러오지 못했습니다. 다시 시도해 주세요.";
  }
}

area.addEventListener("change", async () => {
  const request = ++regionRequest;
  sigungu.disabled = true;
  fillOptions(sigungu, "전체");
  regionNote.textContent = "";
  if (!area.value || area.value === "all") return;
  try {
    const res = await fetch("/api/regions?area_code=" + encodeURIComponent(area.value));
    if (!res.ok) throw Error();
    const data = await res.json();
    if (request !== regionRequest) return;
    fillOptions(sigungu, "전체", data.regions);
    sigungu.disabled = false;
  } catch {
    if (request === regionRequest) regionNote.textContent = "세부 지역을 불러오지 못했습니다. 시·도 전체 검색은 가능합니다.";
  }
});
retry.addEventListener("click", loadAreas);

function message(text, error = false) {
  searchStatus.textContent = text;
  searchStatus.dataset.error = String(error);
}
function fallbackPhoto() {
  const el = document.createElement("div");
  el.className = "place-photo photo-fallback";
  el.textContent = "등록된 사진이 없습니다.";
  return el;
}
function renderPlaces(places) {
  list.replaceChildren();
  for (const place of places) {
    const card = document.createElement("article");
    card.className = "place-card";
    let photo = fallbackPhoto();
    if (typeof place.image_url === "string" && /^https?:\/\//i.test(place.image_url)) {
      const img = document.createElement("img");
      img.className = "place-photo";
      img.src = place.image_url.replace(/^http:\/\//i, "https://");
      img.alt = place.name;
      img.loading = "lazy";
      img.addEventListener("error", () => img.replaceWith(fallbackPhoto()), { once: true });
      photo = img;
    }
    const body = document.createElement("div");
    body.className = "place-copy";
    const title = document.createElement("h3");
    title.textContent = place.name;
    const address = document.createElement("p");
    address.textContent = place.address || "주소 정보 없음";
    const reason = document.createElement("p");
    reason.className = "reason";
    reason.textContent = place.reason ? "AI 추천 이유 · " + place.reason : "추천 이유를 불러오지 못했습니다.";
    body.append(title, address, reason);
    card.append(photo, body);
    list.append(card);
  }
  results.hidden = false;
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (busy) return;
  if (!mood.value.trim()) {
    message("지금의 기분과 상황을 먼저 입력해 주세요.", true);
    mood.focus();
    return;
  }
  const type = form.querySelector('input[name="type"]:checked');
  const payload = {
    area_code: area.value || null, sigungu_code: sigungu.value || null,
    content_type_id: type && type.value !== "" ? Number(type.value) : null,
    mood_text: document.getElementById("mood").value.trim(),
    tone: form.querySelector('input[name="tone"]:checked').value
  };
  busy = true;
  searchButton.disabled = true;
  analyzeButton.disabled = true;
  regenerate.disabled = true;
  currentToken = null;
  reasonStatus.textContent = "";
  results.hidden = true;
  list.replaceChildren();
  message("여행지를 찾고 있어요. 잠시만 기다려 주세요.");
  try {
    const res = await fetch("/api/places", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
    if (!res.ok) throw Error();
    const data = await res.json();
    if (data.status === "error") { message(data.message, true); return; }
    if (data.status === "empty" || !data.places?.length) { message("조건에 맞는 장소가 없습니다. 다른 조건으로 검색해 보세요."); return; }
    renderPlaces(data.places);
    currentToken = data.token;
    resultTone.value = payload.tone;
    message("조건에 맞는 여행지 " + data.places.length + "곳을 찾았어요.");
    reasonStatus.textContent = data.notice || "";
  } catch {
    message("장소 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요.", true);
  } finally {
    busy = false;
    searchButton.disabled = false;
    analyzeButton.disabled = false;
    regenerate.disabled = !currentToken;
  }
});
analyzeButton.addEventListener("click", async () => {
  if (busy) return;
  if (!mood.value.trim()) { analyzeStatus.textContent = "먼저 원하는 여행이나 기분을 입력해 주세요."; mood.focus(); return; }
  busy = true; analyzeButton.disabled = true; searchButton.disabled = true; regenerate.disabled = true;
  analyzeStatus.textContent = "여행 조건을 분석하는 중…";
  try {
    const res = await fetch("/api/analyze", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({text:mood.value})});
    if (!res.ok) throw Error();
    const data = await res.json();
    if (data.area_code && [...area.options].some(o => o.value === data.area_code)) area.value = data.area_code;
    else area.value = "";
    area.dispatchEvent(new Event("change"));
    const input = [...form.querySelectorAll('input[name="type"]')].find(i => i.value === String(data.content_type_id));
    if (input) input.checked = true;
    analyzeStatus.textContent = (data.used_ai ? "AI 추천 조건" : "키워드 기반 추천 조건") + (data.tags.length ? ": " + data.tags.join(" · ") : "") + ". 조건을 직접 바꿀 수도 있어요.";
  } catch {
    analyzeStatus.textContent = "조건을 분석하지 못했습니다. 직접 선택하거나 바로 검색하세요.";
  } finally { busy = false; analyzeButton.disabled = false; searchButton.disabled = false; regenerate.disabled = !currentToken; }
});
regenerate.addEventListener("click", async () => {
  if (busy || !currentToken) return;
  busy = true; regenerate.disabled = true; searchButton.disabled = true; analyzeButton.disabled = true;
  reasonStatus.textContent = "추천 이유를 다시 만들고 있어요…";
  try {
    const res = await fetch("/api/reasons", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({token:currentToken,tone:resultTone.value})});
    if (!res.ok) throw Error();
    const data = await res.json();
    if (!data.places?.some(p => p.reason)) { reasonStatus.textContent = "추천 이유를 다시 만들지 못했습니다. 기존 결과를 유지합니다."; return; }
    renderPlaces(data.places);
    reasonStatus.textContent = data.notice || "같은 장소의 추천 이유를 새 말투로 바꿨어요.";
    form.querySelector('input[name="tone"][value="' + resultTone.value + '"]').checked = true;
  } catch { reasonStatus.textContent = "추천 이유 재생성에 실패했습니다. 다시 검색하거나 재시도해 주세요."; }
  finally { busy = false; regenerate.disabled = false; searchButton.disabled = false; analyzeButton.disabled = false; }
});
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
let recognition = null;
voiceButton.addEventListener("click", () => {
  if (!Recognition) { analyzeStatus.textContent = "이 브라우저는 음성 인식을 지원하지 않습니다. Chrome 또는 Edge에서 시도하거나 글자로 입력해 주세요."; return; }
  if (recognition) { recognition.stop(); return; }
  try {
    recognition = new Recognition();
    recognition.lang = "ko-KR"; recognition.interimResults = false;
    recognition.onresult = e => { mood.value = (mood.value + " " + e.results[0][0].transcript).trim().slice(0,300); analyzeStatus.textContent = "음성 입력이 완료됐어요. 내용은 직접 수정할 수 있어요."; };
    recognition.onerror = e => {
      const errors = {"not-allowed":"마이크 권한이 거부됐어요. 주소창 왼쪽의 사이트 설정에서 마이크 권한을 허용해 주세요.",
                      "audio-capture":"사용할 마이크를 찾지 못했어요. 마이크 연결을 확인해 주세요.",
                      "no-speech":"음성이 감지되지 않았어요. 다시 말해 주세요.",
                      "network":"음성 인식 서비스에 연결하지 못했어요. 인터넷 연결을 확인하거나 글자로 입력해 주세요."};
      analyzeStatus.textContent = errors[e.error] || "음성 인식에 실패했어요. 직접 입력할 수 있어요.";
    };
    recognition.onend = () => { recognition = null; voiceButton.textContent = "🎙 음성 입력"; voiceButton.setAttribute("aria-label","음성 입력 시작"); };
    analyzeStatus.textContent = "마이크를 준비하는 중…";
    recognition.onstart = () => { analyzeStatus.textContent = "말해 주세요. 브라우저의 음성 인식 서비스에서 처리될 수 있습니다."; };
    recognition.start(); voiceButton.textContent = "■ 음성 입력 중지"; voiceButton.setAttribute("aria-label","음성 입력 중지");
  } catch { recognition = null; voiceButton.textContent = "🎙 음성 입력"; analyzeStatus.textContent = "마이크를 시작할 수 없습니다."; }
});
checkServer();
loadAreas();
