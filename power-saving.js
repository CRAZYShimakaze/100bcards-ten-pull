(function installPowerSaving() {
  if (document.documentElement.dataset.cardPowerSaving) return;
  document.documentElement.dataset.cardPowerSaving = '1';

  // Render once when idle; retain continuous frames for tearing and settling.
  const originalPackFrame = packFrame;
  packFrame = function packFrame(now) {
    if (screen !== 'home' || document.hidden) {
      pack3d.raf = 0;
      return;
    }
    const interacting = grip || progress > 0 || opening || swapping;
    const settling = now - pack3d.active < 900 && (pack3d.spin > .001 || pack3d.face > .01);
    const moving = interacting || settling || motes.length;
    if (!moving) {
      pack3d.spin = 0;
      pack3d.face = 0;
      pack3d.drawn = -Infinity;
    }
    originalPackFrame(now);
    if (!moving && pack3d.raf) {
      cancelAnimationFrame(pack3d.raf);
      pack3d.raf = 0;
    }
  };
  if (pack3d.raf) cancelAnimationFrame(pack3d.raf);
  pack3d.raf = 0;

  // The original main pack used DPR 2 even on phones. Use its existing budget.
  sizePack3d = function sizePack3d() {
    if (!pack3d.ok) return;
    const canvas = pack3d.canvas;
    const dpr = renderDpr();
    const width = Math.round(canvas.clientWidth * dpr);
    const height = Math.round(canvas.clientHeight * dpr);
    if (width && height && (canvas.width !== width || canvas.height !== height)) {
      canvas.width = width;
      canvas.height = height;
    }
  };

  // Particle lifetime uses elapsed time, so fewer frames do not slow ceremonies.
  const originalFxLoop = fxLoop;
  fxLoop = function fxLoop(now) {
    fxRaf = 0;
    if (mobileRender && !document.hidden && now - fxLast < 50) {
      fxRaf = requestAnimationFrame(fxLoop);
      return;
    }
    originalFxLoop(now);
  };

  let managedPixelTimer = 0;
  function syncPortraitTimer() {
    const wanted = !document.hidden && !motion.matches && pxLive.size &&
      (screen === 'binder' || screen === 'result' && ctaRow.classList.contains('waiting'));
    if (!wanted || pxTimer !== managedPixelTimer) {
      if (pxTimer) clearInterval(pxTimer);
      if (managedPixelTimer && managedPixelTimer !== pxTimer) clearInterval(managedPixelTimer);
      pxTimer = managedPixelTimer = 0;
    }
    if (wanted && !pxTimer) {
      pxTimer = managedPixelTimer = setInterval(pxTick, mobileRender ? 500 : 250);
    }
  }
  const originalPortrait = portrait;
  portrait = function portrait(canvas, person) {
    originalPortrait(canvas, person);
    syncPortraitTimer();
  };

  const pausedAnimations = new Set();
  function syncPowerSaving() {
    syncPortraitTimer();
    if (typeof document.getAnimations !== 'function') return;
    const active = !document.hidden && (opening || grip || progress > 0 || swapping ||
      chestBusy || screen === 'result' && ctaRow.classList.contains('waiting'));
    const animations = document.getAnimations();
    const current = new Set(animations);
    for (const animation of pausedAnimations) {
      if (!current.has(animation)) pausedAnimations.delete(animation);
    }
    for (const animation of animations) {
      if (animation.effect?.getTiming().iterations !== Infinity) continue;
      if (active) {
        if (pausedAnimations.delete(animation)) animation.play();
      } else if (animation.playState === 'running' || animation.playState === 'pending') {
        animation.pause();
        pausedAnimations.add(animation);
      }
    }
  }
  let syncTimer = 0;
  function schedulePowerSync() {
    if (syncTimer) return;
    syncTimer = setTimeout(() => {
      syncTimer = 0;
      syncPowerSaving();
    }, 50);
  }
  // Observe UI transitions, never per-frame style updates or canvas pixels.
  const observer = new MutationObserver(schedulePowerSync);
  observer.observe(document.body, {
    subtree: true, childList: true, attributes: true,
    attributeFilter: ['class', 'hidden'],
  });
  document.addEventListener('animationstart', schedulePowerSync);
  document.addEventListener('visibilitychange', () => {
    if (document.hidden && pack3d.raf) {
      cancelAnimationFrame(pack3d.raf);
      pack3d.raf = 0;
    }
    syncPowerSaving();
  });
  motion.addEventListener?.('change', schedulePowerSync);
  syncPowerSaving();
  wakePack();
})();
