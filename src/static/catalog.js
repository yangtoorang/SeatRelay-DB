const dots = document.querySelector(".arrows");
const refreshSlides = () => {
  const slides = [...document.querySelectorAll('.feature')];
  const spotlight = document.querySelector('.spotlight');
  if (spotlight) spotlight.hidden = !slides.length;
  if (!slides.length) return;
  const current = slides.findIndex(slide => !slide.hidden);
  if (current < 0) slides[0].hidden = false;
  if (dots) {
    dots.hidden = slides.length < 2;
    document.querySelector('#slide-number').textContent = String(Math.max(0,current)+1).padStart(2,'0');
    document.querySelector('#slide-total').textContent = String(slides.length).padStart(2,'0');
  }
};
document.addEventListener('posterremoved',refreshSlides);
refreshSlides();
if (dots) {
  const show = step => {
    const slides = [...document.querySelectorAll('.feature')];
    if (slides.length<2) return;
    const current = Math.max(0,slides.findIndex(slide=>!slide.hidden));
    slides[current].hidden=true;
    slides[(current+step+slides.length)%slides.length].hidden=false;
    refreshSlides();
  };
  dots.querySelectorAll('button').forEach((button, i) => button.onclick = () => show(i ? 1 : -1));
  const area = document.querySelector(".slides");
  let origin;
  area.addEventListener('touchstart', e => origin = e.touches[0], {passive:true});
  area.addEventListener('touchend', e => {
    if (!origin) return;
    const dx = origin.clientX - e.changedTouches[0].clientX;
    const dy = origin.clientY - e.changedTouches[0].clientY;
    if (Math.abs(dx)>45 && Math.abs(dx)>Math.abs(dy)*1.5) show(Math.sign(dx));
    origin = null;
  });
}
document.querySelectorAll('.strip').forEach(strip => {
  const controls = strip.closest('.shelf').querySelector('.controls');
  const [prev, next] = controls.querySelectorAll("button");
  const update = () => {
    controls.hidden = strip.scrollWidth <= strip.clientWidth + 2;
    prev.disabled = strip.scrollLeft < 2;
    next.disabled = strip.scrollWidth - strip.clientWidth - strip.scrollLeft < 2;
  };
  [prev,next].forEach((btn,i) => btn.addEventListener('click', () => {
    if (strip.children.length < 2) return;
    const step = strip.children[1].offsetLeft - strip.children[0].offsetLeft;
    strip.scrollBy({left: (i ? 1 : -1) * step * Math.max(1, Math.round(strip.clientWidth/step)), behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'});
  }));
  strip.addEventListener('scroll',update,{passive:true});
  document.addEventListener("posterremoved",update);
  new ResizeObserver(update).observe(strip);
  update();
});
const genre = document.querySelector('.categories [aria-current]');
if (genre) genre.parentElement.scrollLeft = genre.offsetLeft - genre.parentElement.offsetLeft - 40;
