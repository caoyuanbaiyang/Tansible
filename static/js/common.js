/* 公共前端工具 */
(function (global) {
  'use strict';

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function toast(message, isError) {
    var box = document.querySelector('#toast');
    if (!box) { return; }
    box.textContent = message;
    box.className = 'ff-toast show' + (isError ? ' error' : '');
    window.setTimeout(function () { box.className = 'ff-toast'; }, 3000);
  }

  async function api(url, options) {
    var opts = options || {};
    opts.headers = Object.assign({ 'Content-Type': 'application/json' }, opts.headers || {});
    var response = await fetch(url, opts);
    var data;
    try { data = await response.json(); } catch (e) { throw new Error('接口返回格式错误'); }
    if (!response.ok || data.ok === false) { throw new Error(data.error || '请求失败'); }
    return data;
  }

  function copyToClipboard(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var area = document.createElement('textarea');
      area.value = text;
      area.style.position = 'fixed';
      area.style.opacity = '0';
      document.body.appendChild(area);
      area.select();
      try {
        document.execCommand('copy') ? resolve() : reject(new Error('copy failed'));
      } catch (e) {
        reject(e);
      } finally {
        document.body.removeChild(area);
      }
    });
  }

  global.FF = { esc: esc, toast: toast, api: api, copyToClipboard: copyToClipboard };
})(window);
