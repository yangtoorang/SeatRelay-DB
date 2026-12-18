// 사용자가 확인한 예매 번호만 서버에서 읽음 처리한다.
function showAssignment(assignment, live = false) {
  const ack = assignment.querySelector('#acknowledge');
  const error = assignment.querySelector('#ack-error');
  if (location.pathname === '/mine') ack.querySelector('#open-mine').textContent = '확인했어요';
  assignment.addEventListener('close', () => assignment.remove(), { once: true });
  let saving = false;
  assignment.addEventListener('cancel', e => {
    e.preventDefault();
    ack.requestSubmit();
  });
  ack.addEventListener('submit', async e => {
    e.preventDefault();
    if (saving) return;
    saving = true;
    error.hidden = true;
    const buttons = [...ack.querySelectorAll('button')];
    buttons.forEach(b => b.disabled = true);
    try {
      const response = await fetch(ack.action, {
        method:'POST', body: new URLSearchParams(new FormData(ack)),
        headers:{'X-SeatRelay':'dialog'}, redirect:'error'
      });
      if (response.status !== 204) throw new Error();
      assignment.close();
      if (e.submitter?.id === 'open-mine' && location.pathname !== '/mine') location.assign('/mine');
      else if (live && (location.pathname === '/mine' || document.querySelector('.my-queue'))) location.reload();
    } catch {
      error.hidden = false;
      saving = false;
      buttons.forEach(b => b.disabled = false);
      ack.querySelector('.close').type = 'button';
      ack.querySelector('.close').onclick = () => assignment.close();
    }
  });
  assignment.showModal();
}

const initialNotice = document.getElementById('assignment-dialog');
if (initialNotice) showAssignment(initialNotice);
const token = document.body.dataset.notify;
if (token) {
  let active = true, checking = false, checked = Date.now();
  const canCheck = () => active && !document.hidden && document.hasFocus()
    && !document.querySelector('dialog[open], [aria-busy="true"]');
  async function checkNotice() {
    if (checking || !canCheck() || Date.now() - checked < 8000) return;
    checking = true;
    checked = Date.now();
    try {
      const response = await fetch('/assignments/pending', {
        headers: {'X-SeatRelay-Session':token}, cache:'no-store', redirect:'error',
        signal:AbortSignal.timeout(10000)
      });
      if (response.status === 401) active = false;
      if (response.status !== 200) return;
      const fragment = document.createElement('template');
      fragment.innerHTML = await response.text();
      const dialog = fragment.content.querySelector('#assignment-dialog');
      if (dialog && canCheck()) {
        document.body.appendChild(dialog);
        showAssignment(dialog, true);
      }
    } catch { /* 연결 복구 후 다시 확인한다. */ }
    finally { checking = false; }
  }
  setInterval(checkNotice, 20000);
  window.addEventListener('focus',checkNotice);
  document.addEventListener('visibilitychange',checkNotice);
}

const confirmation = document.querySelector('#confirm-dialog');
if (confirmation) {
  let pending;
  document.querySelectorAll('form[data-confirm]').forEach(form => {
    form.addEventListener('submit', e => {
      e.preventDefault();
      pending = form;
      document.querySelector('#confirm-title').textContent = form.dataset.confirm;
      document.querySelector('#detail').textContent = form.dataset.detail;
      document.querySelector('#confirm-button').textContent = form.querySelector('button').textContent;
      confirmation.returnValue = 'no';
      confirmation.showModal();
    });
  });
  confirmation.addEventListener('close', () => {
    if (confirmation.returnValue === 'yes' && pending) {
      pending.querySelector('button').disabled = true;
      pending.submit();
    }
    pending = null;
  });
}
const date = document.querySelector('.date-search input');
if (date) {
  date.addEventListener('click', () => {
    try { date.showPicker?.(); } catch { /* 기본 날짜 입력 사용 */ }
  });
  date.addEventListener('change', () => date.form.requestSubmit());
}
document.querySelectorAll('.artwork img,.visual').forEach(image => {
  const fail = () => {
      const tile=image.closest('.work,.feature') || image.closest('.artwork');
      if (!tile) { image.hidden=true; return; }
      const shelf=tile.closest('.shelf');
      tile.remove();
      if (shelf && !shelf.querySelector('.work')) {
        if (shelf.querySelector('.grid')) {
          shelf.querySelector('.grid').textContent='포스터를 불러오지 못했어요. 잠시 후 다시 시도해 주세요.';
        } else shelf.remove();
      }
      document.dispatchEvent(new Event('posterremoved'));
  };
  image.addEventListener('error',fail);
  if (image.complete && !image.naturalWidth) fail();
});
window.addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
