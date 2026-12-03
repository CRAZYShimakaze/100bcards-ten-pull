// ==UserScript==
// @name         100bcards 普通包十连开
// @namespace    local.100bcards.ten-pull
// @version      1.0.3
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
  const extension = __EXTENSION_SOURCE__;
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
