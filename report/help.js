// Use the same explanation for assistive technology, keyboard focus and hover.
(() => {
  const tip = document.createElement('div');
  tip.id = 'control-help';
  tip.setAttribute('role', 'tooltip');
  tip.hidden = true;
  document.body.append(tip);
  let active, timer;

  function hide() {
    clearTimeout(timer);
    active = null;
    tip.hidden = true;
  }

  function show(event) {
    if (event.pointerType === 'touch') return;
    const keyboard = event.type === 'focusin';
    if (keyboard && !event.target.matches(':focus-visible')) return;
    const target = event.target.closest('[aria-description]') || event.target.closest('label')?.control;
    if (!target?.hasAttribute('aria-description') || active === target) return;
    hide();
    active = target;
    timer = setTimeout(
      () => {
        if (!target.getClientRects().length) return hide();
        const box = target.getBoundingClientRect();
        tip.textContent = target.getAttribute('aria-description');
        tip.hidden = false;
        const left = box.left + (box.width - tip.offsetWidth) / 2;
        const top = box.top - tip.offsetHeight - 9;
        tip.style.left = Math.max(12, Math.min(left, innerWidth - tip.offsetWidth - 12)) + 'px';
        tip.style.top = (top >= 8 ? top : box.bottom + 9) + 'px';
      },
      keyboard ? 0 : 250,
    );
  }
  document.addEventListener('pointerover', show);
  document.addEventListener('pointerout', (event) => {
    if (active && !active.contains(event.relatedTarget)) hide();
  });
  document.addEventListener('focusin', show);
  document.addEventListener('focusout', hide);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') hide();
  });
  document.addEventListener('click', hide);
  document.addEventListener('scroll', hide, true);
  window.addEventListener('resize', hide);
  window.addEventListener('hashchange', hide);
})();
