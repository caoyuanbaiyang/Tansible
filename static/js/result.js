/* 统一结果页：作业轮询 / 内联结果、搜索筛选、列勾选复制 */
(function () {
  'use strict';

  var esc = window.FF.esc;
  var api = window.FF.api;
  var copyToClipboard = window.FF.copyToClipboard;
  var init = window.TASK_RUN_INIT || {};
  var jobId = init.job_id || window.location.pathname.split('/').pop();
  var inlineJob = init.inline && init.job ? init.job : null;
  var currentJob = null;

  var textFilters = [
    { op: 'taskOp', value: 'taskValue', field: 'taskname' },
    { op: 'moduleOp', value: 'moduleValue', field: 'modelname' },
    { op: 'hostOp', value: 'hostValue', field: 'hostname' },
    { op: 'contentOp', value: 'contentValue', field: 'msg' }
  ];
  var numberFilter = { op: 'secondOp', value: 'secondValue', field: 'costtime' };

  function textValue(row, field) {
    return String(row[field] == null ? '' : row[field]);
  }

  function matchText(value, op, input) {
    var v = String(value).toLowerCase();
    var i = String(input).toLowerCase().trim();
    switch (op) {
      case 'contains': return v.indexOf(i) >= 0;
      case 'not_contains': return v.indexOf(i) < 0;
      case 'eq': return v === i;
      case 'ne': return v !== i;
      case 'empty': return v === '';
      case 'not_empty': return v !== '';
      default: return true;
    }
  }

  function matchNumber(value, op, input) {
    if (op === 'empty') return String(value) === '';
    if (op === 'not_empty') return String(value) !== '';
    if (op === 'none') return true;
    var num = parseFloat(value);
    var target = parseFloat(input);
    if (isNaN(num) || isNaN(target)) return false;
    switch (op) {
      case 'gt': return num > target;
      case 'gte': return num >= target;
      case 'eq': return num === target;
      case 'lt': return num < target;
      case 'lte': return num <= target;
      default: return true;
    }
  }

  function modeLabel(job) {
    if (job.mode === 'all') return '全部任务';
    if (job.mode === 'legacy') return '配置文件执行';
    return '单任务';
  }

  function renderMeta(job) {
    var results = job.results || [];
    var success = results.filter(function (r) { return r.status === 'success'; }).length;
    var failed = results.filter(function (r) { return r.status !== 'success'; }).length;
    var tasks = {};
    results.forEach(function (r) { tasks[r.taskname || '未命名'] = 1; });

    document.querySelector('#jobMeta').textContent =
      (job.id || '—') + ' · ' + modeLabel(job) + ' · 线程数 ' + (job.workers || 0);
    document.querySelector('#jobMessage').textContent = job.message || '';
    document.querySelector('#metricJobs').textContent = String(Object.keys(tasks).length);
    document.querySelector('#metricHosts').textContent = String(results.length);
    document.querySelector('#metricSuccess').textContent = String(success);
    document.querySelector('#metricFailed').textContent = String(failed);
    document.querySelector('#metricElapsed').textContent = String(job.elapsed || 0) + 's';

    var errorBox = document.querySelector('#jobError');
    if (job.error) {
      errorBox.textContent = job.error;
      errorBox.className = 'ff-job-error';
    } else {
      errorBox.textContent = '';
      errorBox.className = '';
    }

    var reportBtn = document.querySelector('#reportBtn');
    if (job.report_path) {
      reportBtn.disabled = false;
      reportBtn.onclick = function () {
        window.location.href = '/task_report/' + encodeURIComponent(job.report_path.split('/').pop());
      };
    } else {
      reportBtn.disabled = true;
      reportBtn.onclick = null;
    }
  }

  function renderRows() {
    var body = document.querySelector('#resultRows');
    var results = (currentJob && currentJob.results) || [];
    body.innerHTML = results.map(function (r) {
      var ok = r.status === 'success';
      var msg = String(r.msg == null ? '' : r.msg).replace(/\r\n/g, '\n');
      return '<tr data-status="' + esc(r.status || '') + '">' +
        '<td class="' + (ok ? 'ff-status-ok' : 'ff-status-bad') + '">' + esc(r.status || '') + '</td>' +
        '<td>' + esc(r.taskname || '') + '</td>' +
        '<td>' + esc(r.modelname || '') + '</td>' +
        '<td>' + esc(r.hostname || '') + '</td>' +
        '<td>' + esc(Number(r.costtime || 0).toFixed(1)) + 's</td>' +
        '<td class="ff-msg">' + esc(msg) + '</td>' +
        '</tr>';
    }).join('') || '<tr><td colspan="6" class="ff-muted">' +
      (currentJob && currentJob.status === 'running' ? '任务执行中，请稍候...' : '暂无执行结果') + '</td></tr>';
    applyFilters();
  }

  function syncToggle(opEl, valueEl) {
    var disabled = opEl.value === 'empty' || opEl.value === 'not_empty' || opEl.value === 'none';
    valueEl.disabled = disabled;
    if (disabled) { valueEl.value = ''; }
  }

  function visibleRows() {
    return Array.prototype.slice.call(document.querySelectorAll('#resultRows tr'))
      .filter(function (row) { return row.style.display !== 'none' && row.querySelector('td'); });
  }

  function applyFilters() {
    var status = document.querySelector('#resultFilter').value;
    var shown = 0;
    Array.prototype.slice.call(document.querySelectorAll('#resultRows tr')).forEach(function (row) {
      var cells = row.querySelectorAll('td');
      if (cells.length < 6) { return; }
      var rowStatus = cells[0].textContent.trim();
      var ok = status === 'all' || rowStatus === status;
      if (ok) {
        for (var i = 0; i < textFilters.length; i++) {
          var f = textFilters[i];
          var op = document.querySelector('#' + f.op).value;
          var input = document.querySelector('#' + f.value).value;
          var value = textValue((currentJob.results || [])[Array.prototype.indexOf.call(
            document.querySelectorAll('#resultRows tr'), row
          )] || {}, f.field);
          if (!matchText(value, op, input)) { ok = false; break; }
        }
      }
      if (ok) {
        var op = document.querySelector('#' + numberFilter.op).value;
        var input = document.querySelector('#' + numberFilter.value).value;
        var numCell = cells[4].textContent.trim().replace('s', '');
        if (!matchNumber(numCell, op, input)) { ok = false; }
      }
      row.style.display = ok ? '' : 'none';
      if (ok) { shown++; }
    });
    document.querySelector('#resultCount').textContent = '共 ' + shown + ' 条结果';
  }

  function bindFilters() {
    document.querySelector('#resultFilter').addEventListener('change', applyFilters);
    textFilters.forEach(function (f) {
      var opEl = document.querySelector('#' + f.op);
      var valueEl = document.querySelector('#' + f.value);
      opEl.addEventListener('change', function () { syncToggle(opEl, valueEl); applyFilters(); });
      valueEl.addEventListener('input', applyFilters);
    });
    var nOp = document.querySelector('#' + numberFilter.op);
    var nValue = document.querySelector('#' + numberFilter.value);
    nOp.addEventListener('change', function () { syncToggle(nOp, nValue); applyFilters(); });
    nValue.addEventListener('input', applyFilters);
  }

  function bindCopy() {
    var statusTimer = null;
    function showStatus(message, isError) {
      var box = document.querySelector('#copyStatus');
      box.textContent = message;
      box.className = 'ff-copy-status ' + (isError ? 'error' : 'ok');
      if (statusTimer) { window.clearTimeout(statusTimer); }
      statusTimer = window.setTimeout(function () { box.textContent = ''; }, 3000);
    }

    document.querySelector('#copyBtn').addEventListener('click', function () {
      var indexes = Array.prototype.slice.call(document.querySelectorAll('.copy-col:checked'))
        .map(function (cb) { return parseInt(cb.dataset.colIndex, 10); })
        .sort(function (a, b) { return a - b; });
      if (!indexes.length) { showStatus('请先勾选要复制的列', true); return; }
      var lines = [];
      visibleRows().forEach(function (row) {
        var cells = row.querySelectorAll('td');
        if (cells.length < 6) { return; }
        lines.push(indexes.map(function (i) { return cells[i].textContent.trim(); }).join('\t'));
      });
      if (!lines.length) { showStatus('没有可复制的数据', true); return; }
      copyToClipboard(lines.join('\n'))
        .then(function () { showStatus('已复制 ' + lines.length + ' 行', false); })
        .catch(function () { showStatus('复制失败，请手动复制', true); });
    });
  }

  async function poll() {
    try {
      var res = await api('/api/jobs/' + encodeURIComponent(jobId));
      currentJob = res.job;
      renderMeta(currentJob);
      renderRows();
      if (currentJob.status === 'running') { window.setTimeout(poll, 1000); }
    } catch (e) {
      document.querySelector('#jobMessage').textContent = e.message;
      document.querySelector('#jobError').textContent = e.message;
      document.querySelector('#jobError').className = 'ff-job-error';
    }
  }

  document.addEventListener('DOMContentLoaded', function () {
    document.querySelector('#backBtn').addEventListener('click', function () { window.location.href = '/'; });
    bindFilters();
    bindCopy();
    if (inlineJob) {
      currentJob = inlineJob;
      renderMeta(currentJob);
      renderRows();
    } else {
      poll();
    }
  });
})();
