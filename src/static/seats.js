function queuePreview(seat, info) {
  info.hidden = seat.dataset.free === "1";
  if (info.hidden) return;
  const count = Number(seat.dataset.waiting);
  info.textContent = "현재 " + count + "명 대기 · 예상 " + (count + 1) + "번";
  const note = document.createElement("small");
  note.textContent = "조회 시점 기준이에요. 실제 순번은 신청할 때 정해져요.";
  info.appendChild(note);
}
const form = document.querySelector("#selection");
if (form) {
  const consent = document.querySelector("#consent");
  const submit = document.querySelector("#submit");
  form.addEventListener("submit", () => {
    submit.disabled = true;
    submit.textContent = "처리 중…";
    form.setAttribute("aria-busy", "true");
    document.querySelectorAll(".seat").forEach(seat => seat.disabled = true);
  });
  for (const seat of document.querySelectorAll(".seat")) {
    seat.addEventListener("click", () => {
      document.querySelector('.seat[aria-pressed="true"]')?.setAttribute("aria-pressed", "false");
      seat.setAttribute("aria-pressed", "true");
      const free = seat.dataset.free === "1";
      form.elements.seat.value = seat.dataset.code;
      form.action = free ? form.dataset.book : form.dataset.wait;
      consent.hidden = free;
      queuePreview(seat, document.getElementById("queue-info"));
      form.elements.agree.required = !free;
      form.elements.agree.checked = false;
      document.querySelector("#choice").textContent = seat.dataset.code + (free ? " · 예매 가능" : " · 취소표 대기");
      submit.textContent = free ? "선택 좌석 예매" : "취소표 대기 신청";
      submit.disabled = false;
    });
  }
}
const dialog = document.getElementById("guest-dialog");
if (dialog) {
  const login = new URL(document.getElementById("login-link").href);
  for (const seat of document.querySelectorAll(".seat")) {
    seat.addEventListener("click", () => {
      queuePreview(seat, document.getElementById("guest-queue"));
      login.searchParams.set("seat", seat.dataset.code);
      document.getElementById("guest-seat").textContent = seat.dataset.code + " 좌석";
      if (typeof dialog.showModal === "function") {
        if (!dialog.open) dialog.showModal();
      } else if (confirm("로그인하면 가능합니다! 로그인 하시겠어요?")) {
        location.assign(login.href);
      }
    });
  }
  document.getElementById("go-login").addEventListener("click", () => {
    dialog.close();
    window.location.assign(login.href);
  });
}
if (form) {
  const code = new URLSearchParams(location.search).get("seat");
  const selected = Array.from(document.querySelectorAll(".seat")).find(s => s.dataset.code === code);
  if (selected) {
    selected.click();
    selected.focus();
  }
}
