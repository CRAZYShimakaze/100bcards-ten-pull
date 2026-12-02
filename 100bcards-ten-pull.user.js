// ==UserScript==
// @name         100bcards 普通包十连开
// @namespace    local.100bcards.ten-pull
// @version      1.0.2
// @description  消耗十个现有基础包，使用原站的十张开包流程。
// @match        https://100bcards.com/
// @run-at       document-start
// @grant        none
// @sandbox      raw
// @inject-into  page
// ==/UserScript==

(async function () {
  'use strict';
  if (location.origin !== 'https://100bcards.com' || location.pathname !== '/') return;
  const extension = "(function installBasicTenPull() {\n    if (!document.getElementById('homeView') || document.getElementById('basicTenPull')) return;\n    // This extension runs inside the original game's closure.\n    if (typeof save === 'undefined' || typeof packCards !== 'function' ||\n        typeof parkPending !== 'function' || typeof syncCurrentPack !== 'function' ||\n        typeof autoTear !== 'function' || typeof shownCount !== 'function' ||\n        !validPackKey('base:10') || packCards('base:10') !== 10) {\n      console.warn('[100bcards 十连开] 网站接口不兼容，未修改存档。');\n      return;\n    }\n\n    const style = document.createElement('style');\n    style.textContent = `\n      #basicTenPullControls { flex:none; text-align:center; margin:8px 0 4px; padding:0 12px; }\n      #basicTenPull { border:1px solid #8c78c9; border-radius:999px; padding:9px 18px;\n        background:linear-gradient(135deg,#34254f,#19162b); color:#eee7ff;\n        font:inherit; font-size:13px; cursor:pointer; touch-action:manipulation; }\n      #basicTenPull:disabled { opacity:.45; cursor:default; }\n      #basicTenPull:focus-visible { outline:2px solid #c6b2ff; outline-offset:3px; }\n      #basicTenPullStatus { margin:5px 0 0; max-width:320px; font-size:11px; color:#c7bedb; }\n      #basicTenPullStatus:empty { display:none; }\n      .card-stage.ten-pull-reveal .card.reveal-0 .card-body {\n        animation:ten-pull-flip .6s cubic-bezier(.25,.8,.25,1) backwards,sway 9s .6s ease-in-out infinite;\n      }\n      .card-stage.ten-pull-reveal .card.reveal-4 .card-body {\n        animation:ten-pull-ur-arrive 1.1s cubic-bezier(.16,.8,.2,1) backwards,sway 9s 1.1s ease-in-out infinite;\n      }\n      @keyframes ten-pull-flip {\n        from { transform:translateY(26px) rotateY(-180deg) scale(.96); }\n        to { transform:rotateY(0deg); }\n      }\n      @keyframes ten-pull-ur-arrive {\n        0% { opacity:0; transform:translateY(40px) scale(.55) rotateX(18deg) rotateY(-180deg); }\n        60% { opacity:1; }\n        100% { transform:none; }\n      }\n    `;\n    document.head.append(style);\n    const controls = document.createElement('div');\n    controls.id = 'basicTenPullControls';\n    const button = document.createElement('button');\n    button.type = 'button';\n    button.id = 'basicTenPull';\n    button.title = '消耗 10 个基础包，连续展示 10 张卡';\n    const status = document.createElement('p');\n    status.id = 'basicTenPullStatus';\n    status.setAttribute('role', 'status');\n    controls.append(button, status);\n    document.getElementById('trayWrap').before(controls);\n\n    const originalRenderPerson = renderPerson;\n    renderPerson = function (person, source, animate = false) {\n      originalRenderPerson(person, source, animate);\n      if (source !== 'home' || revealTotal <= 1 || !animate || motion.matches) return;\n      cardStage.classList.add('ten-pull-reveal');\n      // N cards originally have neither a flip nor a back. Add the missing back\n      // to the newly created body so consecutive N cards each start a fresh flip.\n      const body = card.querySelector('.card-body');\n      if (!body.querySelector('.card-back')) {\n        const back = document.createElement('div');\n        back.className = 'card-back';\n        back.setAttribute('aria-hidden', 'true');\n        body.insertBefore(back, body.querySelector('.card-inner'));\n        prepareCardBackArt();\n      }\n    };\n\n    let busy = false;\n    let displayedCount = null;\n    function canOpen() {\n      return !busy && screen === 'home' && !opening && !swapping && !grip &&\n        progress === 0 && !dialog.open && !chestBusy && shownCount('base:1') >= 10;\n    }\n    function refresh() {\n      const count = shownCount('base:1');\n      // The original language observer may translate this node. Only rewrite it\n      // when the inventory changes, so the two observers cannot trigger a loop.\n      if (count !== displayedCount) {\n        displayedCount = count;\n        button.textContent = `普通包十连开 · 剩余 ${count} 包`;\n      }\n      const disabled = !canOpen();\n      if (button.disabled !== disabled) button.disabled = disabled;\n    }\n\n    button.addEventListener('click', () => {\n      if (!canOpen()) return;\n      busy = true;\n      refresh();\n      status.textContent = '';\n      const snapshot = JSON.stringify(save);\n      try {\n        // Abort before changing inventory if the backup cannot be written.\n        localStorage.setItem(STORE + ':ten-pull-backup', snapshot);\n        parkPending();\n        save.packs['base:1'] -= 10;\n        if (!save.packs['base:1']) delete save.packs['base:1'];\n        save.packs['base:10'] = (save.packs['base:10'] || 0) + 1;\n        save.currentPack = 'base:10';\n        storeSave();\n        if (storageIssue) throw new Error('存档写入失败');\n        syncCurrentPack();\n      } catch (error) {\n        // Restore both the page state and the saved inventory on a failed conversion.\n        save = JSON.parse(snapshot);\n        pending = savedPending();\n        storeSave();\n        try { syncCurrentPack(); } catch { /* Original inventory is already restored. */ }\n        busy = false;\n        status.textContent = '未能开始十连开，卡包数量已恢复。请检查浏览器存储空间。';\n        console.warn('[100bcards 十连开] 合包失败', error);\n        refresh();\n        return;\n      }\n\n      try {\n        // Original code handles the draw, pity, exp, collection, reveal and persistence.\n        autoTear({ detail: 0 });\n      } catch (error) {\n        recoverPackInput();\n        status.textContent = '十连包已保存，可点击中间的卡包继续开包。';\n        console.warn('[100bcards 十连开] 开包中断', error);\n      } finally {\n        busy = false;\n        refresh();\n      }\n    });\n\n    // Observe existing UI updates instead of polling or replacing game functions.\n    const observer = new MutationObserver(refresh);\n    observer.observe(document.getElementById('homeView'), {\n      subtree: true, childList: true, attributes: true,\n      attributeFilter: ['class', 'hidden', 'aria-busy'],\n    });\n    observer.observe(dialog, { attributes: true, attributeFilter: ['open'] });\n    document.addEventListener('visibilitychange', refresh);\n    refresh();\n  })();\n";
  const skipKey = '100bcards-ten-pull-skip-once';
  if (window.__basicTenPullLoading) return;
  try {
    if (sessionStorage.getItem(skipKey)) {
      sessionStorage.removeItem(skipKey);
      return;
    }
  } catch {
    // Do not interrupt the original page if browser storage is unavailable.
    return;
  }
  window.__basicTenPullLoading = true;

  try {
    const response = await fetch(location.href, { credentials: 'same-origin', cache: 'no-cache' });
    if (!response.ok) throw new Error('页面加载失败：' + response.status);
    const original = await response.text();
    let patched = 0;
    const html = original.replace(/(<script\b[^>]*>)([\s\S]*?)(<\/script\s*>)/gi,
      (whole, opening, code, closing) => {
        if (!code.includes("const STORE='human-archive-pixel-2';") ||
            !code.includes('function createPending()')) return whole;
        const tail = /\}\)\(\);\s*$/.exec(code);
        if (!tail) throw new Error('网站脚本结构已更新');
        patched++;
        return opening + code.slice(0, tail.index) + '\n' + extension + '\n' + code.slice(tail.index) + closing;
      });
    if (patched !== 1) throw new Error('未找到兼容的游戏脚本');
    // Wait for the initial parser to finish before replacing its document.
    // Replacing a document from document-start can otherwise race the parser.
    if (document.readyState === 'loading') {
      await new Promise(resolve => document.addEventListener('DOMContentLoaded', resolve, { once: true }));
    }
    window.stop();
    // Execute the added entry point inside the game's own closure, on the same origin.
    document.open();
    document.write(html);
    document.close();
  } catch (error) {
    console.warn('[100bcards 十连开] 加载失败，本次恢复原站', error);
    // Retry the unmodified page once; never touch the game save in the loader.
    sessionStorage.setItem(skipKey, '1');
    location.reload();
  }
})();
