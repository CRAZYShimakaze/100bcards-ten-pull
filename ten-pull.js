(function installBasicTenPull() {
    if (!document.getElementById('homeView') || document.getElementById('basicTenPull')) return;
    // This extension runs inside the original game's closure.
    if (typeof save === 'undefined' || typeof packCards !== 'function' ||
        typeof parkPending !== 'function' || typeof syncCurrentPack !== 'function' ||
        typeof autoTear !== 'function' || typeof shownCount !== 'function' ||
        !validPackKey('base:10') || packCards('base:10') !== 10) {
      console.warn('[100bcards 十连开] 网站接口不兼容，未修改存档。');
      return;
    }

    const style = document.createElement('style');
    style.textContent = `
      #basicTenPullControls { flex:none; text-align:center; margin:8px 0 4px; padding:0 12px; }
      #basicTenPull { border:1px solid #8c78c9; border-radius:999px; padding:9px 18px;
        background:linear-gradient(135deg,#34254f,#19162b); color:#eee7ff;
        font:inherit; font-size:13px; cursor:pointer; touch-action:manipulation; }
      #basicTenPull:disabled { opacity:.45; cursor:default; }
      #basicTenPull:focus-visible { outline:2px solid #c6b2ff; outline-offset:3px; }
      #basicTenPullStatus { margin:5px 0 0; max-width:320px; font-size:11px; color:#c7bedb; }
      #basicTenPullStatus:empty { display:none; }
      .card-stage.ten-pull-reveal .card.reveal-0 .card-body {
        animation:ten-pull-flip .6s cubic-bezier(.25,.8,.25,1) backwards,sway 9s .6s ease-in-out infinite;
      }
      .card-stage.ten-pull-reveal .card.reveal-4 .card-body {
        animation:ten-pull-ur-arrive 1.1s cubic-bezier(.16,.8,.2,1) backwards,sway 9s 1.1s ease-in-out infinite;
      }
      @keyframes ten-pull-flip {
        from { transform:translateY(26px) rotateY(-180deg) scale(.96); }
        to { transform:rotateY(0deg); }
      }
      @keyframes ten-pull-ur-arrive {
        0% { opacity:0; transform:translateY(40px) scale(.55) rotateX(18deg) rotateY(-180deg); }
        60% { opacity:1; }
        100% { transform:none; }
      }
    `;
    document.head.append(style);
    const controls = document.createElement('div');
    controls.id = 'basicTenPullControls';
    const button = document.createElement('button');
    button.type = 'button';
    button.id = 'basicTenPull';
    button.title = '消耗 10 个基础包，连续展示 10 张卡';
    const status = document.createElement('p');
    status.id = 'basicTenPullStatus';
    status.setAttribute('role', 'status');
    controls.append(button, status);
    document.getElementById('trayWrap').before(controls);

    const originalRenderPerson = renderPerson;
    renderPerson = function (person, source, animate = false) {
      originalRenderPerson(person, source, animate);
      if (source !== 'home' || revealTotal <= 1 || !animate || motion.matches) return;
      cardStage.classList.add('ten-pull-reveal');
      // N cards originally have neither a flip nor a back. Add the missing back
      // to the newly created body so consecutive N cards each start a fresh flip.
      const body = card.querySelector('.card-body');
      if (!body.querySelector('.card-back')) {
        const back = document.createElement('div');
        back.className = 'card-back';
        back.setAttribute('aria-hidden', 'true');
        body.insertBefore(back, body.querySelector('.card-inner'));
        prepareCardBackArt();
      }
    };

    let busy = false;
    let displayedCount = null;
    function canOpen() {
      return !busy && screen === 'home' && !opening && !swapping && !grip &&
        progress === 0 && !dialog.open && !chestBusy && shownCount('base:1') >= 10;
    }
    function refresh() {
      const count = shownCount('base:1');
      // The original language observer may translate this node. Only rewrite it
      // when the inventory changes, so the two observers cannot trigger a loop.
      if (count !== displayedCount) {
        displayedCount = count;
        button.textContent = `普通包十连开 · 剩余 ${count} 包`;
      }
      const disabled = !canOpen();
      if (button.disabled !== disabled) button.disabled = disabled;
    }

    button.addEventListener('click', () => {
      if (!canOpen()) return;
      busy = true;
      refresh();
      status.textContent = '';
      const snapshot = JSON.stringify(save);
      try {
        // Abort before changing inventory if the backup cannot be written.
        localStorage.setItem(STORE + ':ten-pull-backup', snapshot);
        parkPending();
        save.packs['base:1'] -= 10;
        if (!save.packs['base:1']) delete save.packs['base:1'];
        save.packs['base:10'] = (save.packs['base:10'] || 0) + 1;
        save.currentPack = 'base:10';
        storeSave();
        if (storageIssue) throw new Error('存档写入失败');
        syncCurrentPack();
      } catch (error) {
        // Restore both the page state and the saved inventory on a failed conversion.
        save = JSON.parse(snapshot);
        pending = savedPending();
        storeSave();
        try { syncCurrentPack(); } catch { /* Original inventory is already restored. */ }
        busy = false;
        status.textContent = '未能开始十连开，卡包数量已恢复。请检查浏览器存储空间。';
        console.warn('[100bcards 十连开] 合包失败', error);
        refresh();
        return;
      }

      try {
        // Original code handles the draw, pity, exp, collection, reveal and persistence.
        autoTear({ detail: 0 });
      } catch (error) {
        recoverPackInput();
        status.textContent = '十连包已保存，可点击中间的卡包继续开包。';
        console.warn('[100bcards 十连开] 开包中断', error);
      } finally {
        busy = false;
        refresh();
      }
    });

    // Observe existing UI updates instead of polling or replacing game functions.
    const observer = new MutationObserver(refresh);
    observer.observe(document.getElementById('homeView'), {
      subtree: true, childList: true, attributes: true,
      attributeFilter: ['class', 'hidden', 'aria-busy'],
    });
    observer.observe(dialog, { attributes: true, attributeFilter: ['open'] });
    document.addEventListener('visibilitychange', refresh);
    refresh();
  })();
