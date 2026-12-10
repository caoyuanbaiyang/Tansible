(function () {
  'use strict';

  var $ = function (selector, root) { return (root || document).querySelector(selector); };
  var $$ = function (selector, root) { return Array.prototype.slice.call((root || document).querySelectorAll(selector)); };

  function esc(value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (c) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c];
    });
  }

  function toast(message, isError) {
    var box = $('#toast');
    if (!box) { return; }
    box.textContent = message;
    box.className = 'tr-toast show' + (isError ? ' error' : '');
    window.setTimeout(function () { box.className = 'tr-toast'; }, 4000);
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

  function uid(prefix) {
    return (prefix || 't') + '_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 7);
  }

  // 按内容行数计算编辑框高度：每行约 18px（12px 字号 × 1.5 行高），上下 padding 约 14px
  function calcTextareaHeight(text) {
    var lines = String(text == null ? '' : text).split('\n').length;
    return Math.max(80, Math.min(560, lines * 18 + 14));
  }

  var DRAFT_VERSION = 2;

  function readDraft() {
    try {
      var raw = JSON.parse(localStorage.getItem('task_run_draft') || '{}');
      if (raw.version !== DRAFT_VERSION && Array.isArray(raw.tasks)) {
        raw.tasks = raw.tasks.map(function (task) {
          if (Array.isArray(task.operations)) { return task; }
          return {
            id: task.id || uid(),
            hosts: task.hosts || [],
            hostDetails: task.hostDetails || [],
            groups: task.groups || [],
            operations: [{
              id: uid('o'),
              name: task.name || '',
              module: task.module || 'Tshell',
              config_text: task.config_text || ''
            }]
          };
        });
        raw.version = DRAFT_VERSION;
      }
      return raw;
    } catch (e) { return {}; }
  }

  function writeDraft() {
    if (document.body.dataset.page !== 'config') { return; }
    localStorage.setItem('task_run_draft', JSON.stringify({
      version: DRAFT_VERSION,
      tasks: window.__tasks,
      workers: window.__workers,
      actionPath: window.__actionPath
    }));
  }

  function initConfigPage() {
    var FALLBACK_TEMPLATE = "cmd: 'hostname'\ntimeout: 10\n";
    var init = window.TASK_RUN_INIT || {};
    var status = init.status || {};
    var modules = [];
    var moduleMap = {};
    var draft = readDraft();
    var tasks = Array.isArray(draft.tasks) && draft.tasks.length ? draft.tasks : [newTask()];
    var workers = draft.workers || 4;
    var actionPath = draft.actionPath || init.default_action_file || 'config/action_generated.yaml';

    window.__tasks = tasks;
    window.__workers = workers;
    window.__actionPath = actionPath;

    function newOperation() {
      return {
        id: uid('o'),
        name: '',
        module: 'Tshell',
        config_text: moduleMap.Tshell ? moduleMap.Tshell.template : FALLBACK_TEMPLATE
      };
    }

    function newTask() {
      return { id: uid(), hosts: [], hostDetails: [], groups: [], operations: [newOperation()] };
    }

    function templateFor(name) {
      return moduleMap[name] ? moduleMap[name].template : '';
    }

    function findTask(id) {
      for (var i = 0; i < tasks.length; i++) { if (tasks[i].id === id) { return tasks[i]; } }
      return null;
    }

    function findOperation(taskId, opId) {
      var task = findTask(taskId);
      if (!task || !Array.isArray(task.operations)) { return null; }
      for (var i = 0; i < task.operations.length; i++) {
        if (task.operations[i].id === opId) { return task.operations[i]; }
      }
      return null;
    }

    function setStatusUI() {
      $('#hostsFile').value = status.hosts_file || init.default_hosts_file || '';
      $('#groupsFile').value = status.groups_file || init.default_groups_file || '';
      $('#workers').value = workers;
      $('#actionPath').value = actionPath;
      var text = '主机 ' + (status.hosts_count || '0') + ' 台 · 加载于 ' + (status.hosts_loaded_at || '未加载');
      if (status.startup_error) { text += ' · ' + status.startup_error; }
      $('#configStatus').textContent = text;
      $('#groupStatus').textContent = status.groups_loaded
        ? '已加载 ' + (status.groups_count || '0') + ' 个组 · ' + (status.groups_loaded_at || '')
        : '未加载，群组选择不可用';
    }

    function renderTasks() {
      var html = tasks.map(function (task, index) {
        var details = task.hostDetails || [];
        var chips = details.map(function (h) {
          return '<span class="tr-chip">' + esc(h.hostname) + ' · ' + esc(h.ip) + '</span>';
        });
        if (!details.length) {
          chips = (task.hosts || []).map(function (h) { return '<span class="tr-chip">' + esc(h) + '</span>'; });
        }
        chips = chips.concat((task.groups || []).map(function (g) {
          if (g === 'ALL') { return '<span class="tr-chip">ALL · 全部主机</span>'; }
          return '<span class="tr-chip">group: ' + esc(g) + '</span>';
        }));
        var selectedCount = (task.hosts || []).length + (task.groups || []).length;

        if (!Array.isArray(task.operations) || !task.operations.length) {
          task.operations = [newOperation()];
        }
        task.operations.forEach(function (op) { if (!op.id) { op.id = uid('o'); } });

        var opsHtml = task.operations.map(function (op, opIndex) {
          var options = modules.length ? modules.map(function (m) {
            return '<option value="' + esc(m.name) + '"' + (m.available ? '' : ' disabled') + (m.name === op.module ? ' selected' : '') + '>' +
              esc(m.name) + (m.available ? '' : '（' + esc(m.reason) + '）') + '</option>';
          }).join('') : '<option value="' + esc(op.module) + '">' + esc(op.module) + '</option>';

          return '' +
            '<div class="tr-operation" data-op-id="' + esc(op.id) + '">' +
              '<div class="tr-operation-head">' +
                '<span class="tr-operation-title">操作 ' + (opIndex + 1) + '</span>' +
                '<div class="tr-row">' +
                  '<button data-act="run-op" class="primary">运行此操作</button>' +
                  '<button data-act="delete-op" class="danger">删除操作</button>' +
                '</div>' +
              '</div>' +
              '<div class="tr-grid">' +
                '<div class="tr-field"><span class="tr-label">操作名称</span><input data-field="name" value="' + esc(op.name) + '" placeholder="例如：检查磁盘使用率"></div>' +
                '<div class="tr-field"><span class="tr-label">模块，单选</span><select data-field="module">' + options + '</select></div>' +
              '</div>' +
              '<div class="tr-field" style="margin-top:10px;">' +
                '<div class="tr-row tr-between"><span class="tr-label">模块配置，YAML 格式</span><button data-act="template">重置为模板</button></div>' +
                '<textarea data-field="config_text" style="height:' + calcTextareaHeight(op.config_text) + 'px;">' + esc(op.config_text) + '</textarea>' +
              '</div>' +
            '</div>';
        }).join('');

        return '' +
          '<section class="tr-card tr-task" data-id="' + esc(task.id) + '">' +
            '<div class="tr-row tr-between" style="margin-bottom:12px;">' +
              '<div class="tr-card-title" style="margin:0;">任务 ' + (index + 1) + '</div>' +
              '<div class="tr-row">' +
                '<button data-act="run" class="primary">运行当前任务</button>' +
                '<button data-act="delete" class="danger">删除任务</button>' +
              '</div>' +
            '</div>' +
            '<div class="tr-field">' +
              '<span class="tr-label">主机与群组（任务级）</span>' +
              '<div class="tr-row"><button data-act="pick">选择主机</button><span class="tr-muted">' + selectedCount + ' 项已选</span></div>' +
              '<div class="tr-chips">' + (chips.length ? chips.join('') : '<span class="tr-muted">尚未选择主机</span>') + '</div>' +
            '</div>' +
            '<div class="tr-label" style="margin:14px 0 8px;">操作列表</div>' +
            '<div class="tr-ops">' + opsHtml + '</div>' +
            '<div class="tr-row" style="margin-top:12px;">' +
              '<button data-act="add-op">+ 新增操作</button>' +
            '</div>' +
          '</section>';
      }).join('');
      $('#taskList').innerHTML = html;
      writeDraft();
    }

    function applySelection(taskId, payload) {
      var task = findTask(taskId);
      if (!task) { return; }
      task.hosts = (payload.hosts || []).map(function (h) { return h.hostname; });
      task.hostDetails = payload.hosts || [];
      task.groups = payload.groups || [];
      renderTasks();
      toast('已更新主机选择');
    }

    function consumeSelection(taskId) {
      var key = 'task_run_selection_' + taskId;
      var raw = localStorage.getItem(key);
      if (!raw) { return; }
      try {
        var payload = JSON.parse(raw);
        localStorage.removeItem(key);
        applySelectionQuiet(taskId, payload);
      } catch (e) {
        localStorage.removeItem(key);
      }
    }

    function applySelectionQuiet(taskId, payload) {
      var task = findTask(taskId);
      if (!task) { return; }
      task.hosts = (payload.hosts || []).map(function (h) { return h.hostname; });
      task.hostDetails = payload.hosts || [];
      task.groups = payload.groups || [];
    }

    function openHostPicker(taskId) {
      var url = '/hosts?task_id=' + encodeURIComponent(taskId);
      var win = window.open(url, 'task_hosts_' + taskId, 'width=1180,height=820');
      if (!win) { window.location.href = url; }
    }

    function collectPayload() {
      return {
        tasks: tasks,
        workers: workers,
        path: actionPath,
        overwrite: $('#overwriteAction').checked
      };
    }

    $('#taskList').addEventListener('input', function (event) {
      var el = event.target;
      var field = el.dataset.field;
      var opEl = el.closest('.tr-operation');
      var taskEl = el.closest('.tr-task');
      if (!field || !opEl || !taskEl) { return; }
      var op = findOperation(taskEl.dataset.id, opEl.dataset.opId);
      if (!op) { return; }
      if (field === 'config_text') { el.style.height = calcTextareaHeight(el.value) + 'px'; }
      op[field] = el.value;
      writeDraft();
    });

    $('#taskList').addEventListener('change', function (event) {
      var el = event.target;
      if (el.dataset.field !== 'module') { return; }
      var opEl = el.closest('.tr-operation');
      var taskEl = el.closest('.tr-task');
      if (!opEl || !taskEl) { return; }
      var op = findOperation(taskEl.dataset.id, opEl.dataset.opId);
      if (!op) { return; }
      var tpl = templateFor(el.value);
      op.module = el.value;
      if (tpl) { op.config_text = tpl; }
      renderTasks();
    });

    $('#taskList').addEventListener('click', function (event) {
      var button = event.target.closest('[data-act]');
      if (!button) { return; }
      var taskEl = button.closest('.tr-task');
      if (!taskEl) { return; }
      var task = findTask(taskEl.dataset.id);
      if (!task) { return; }
      var opEl = button.closest('.tr-operation');
      var op = opEl ? findOperation(task.id, opEl.dataset.opId) : null;
      var action = button.dataset.act;

      if (action === 'pick') { openHostPicker(task.id); }
      if (action === 'add-op') {
        if (!Array.isArray(task.operations)) { task.operations = []; }
        task.operations.push(newOperation());
        renderTasks();
      }
      if (action === 'delete-op') {
        if (!op) { return; }
        task.operations = task.operations.filter(function (o) { return o.id !== op.id; });
        if (!task.operations.length) { task.operations.push(newOperation()); }
        renderTasks();
      }
      if (action === 'template') {
        if (!op) { return; }
        op.config_text = templateFor(op.module);
        renderTasks();
      }
      if (action === 'delete') {
        tasks = tasks.filter(function (t) { return t.id !== task.id; });
        window.__tasks = tasks;
        if (!tasks.length) { tasks = [newTask()]; window.__tasks = tasks; }
        renderTasks();
      }
      if (action === 'run') { runTasks([task], 'single'); }
      if (action === 'run-op') {
        if (!op) { return; }
        var singleOpTask = {
          id: task.id,
          hosts: task.hosts,
          hostDetails: task.hostDetails,
          groups: task.groups,
          operations: [op]
        };
        runTasks([singleOpTask], 'single');
      }
    });

    $('#addTaskBtn').addEventListener('click', function () {
      tasks.push(newTask());
      window.__tasks = tasks;
      renderTasks();
    });

    $('#workers').addEventListener('change', function (event) {
      workers = event.target.value;
      window.__workers = workers;
      writeDraft();
    });

    $('#actionPath').addEventListener('change', function (event) {
      actionPath = event.target.value;
      window.__actionPath = actionPath;
      writeDraft();
    });

    $('#loadHostsBtn').addEventListener('click', async function () {
      try {
        var res = await api('/api/hosts/load', { method: 'POST', body: JSON.stringify({ path: $('#hostsFile').value }) });
        status = res.status;
        setStatusUI();
        tasks.forEach(function (task) { task.hosts = []; task.hostDetails = []; task.groups = []; });
        renderTasks();
        toast('主机已替换加载：' + res.count + ' 台');
      } catch (e) { toast(e.message, true); }
    });

    $('#loadGroupsBtn').addEventListener('click', async function () {
      try {
        var res = await api('/api/groups/load', { method: 'POST', body: JSON.stringify({ path: $('#groupsFile').value }) });
        status = res.status;
        setStatusUI();
        toast('群组已加载：' + res.count + ' 个');
      } catch (e) { toast(e.message, true); }
    });

    $('#saveActionBtn').addEventListener('click', async function () {
      try {
        var payload = collectPayload();
        var res = await api('/api/action/save', { method: 'POST', body: JSON.stringify(payload) });
        $('#yamlPreview').textContent = res.yaml_text;
        $('#yamlPreview').hidden = false;
        toast('已保存 action 文件：' + res.path);
      } catch (e) { toast(e.message, true); }
    });

    async function runTasks(list, mode) {
      try {
        writeDraft();
        var res = await api('/api/tasks/run', { method: 'POST', body: JSON.stringify({ tasks: list, workers: workers, mode: mode }) });
        var win = window.open(res.result_url, 'task_result_' + res.job_id, 'width=1180,height=820');
        if (!win) { window.location.href = res.result_url; }
      } catch (e) { toast(e.message, true); }
    }

    $('#runAllBtn').addEventListener('click', function () { runTasks(tasks, 'all'); });

    window.addEventListener('message', function (event) {
      if (event.origin !== window.location.origin) { return; }
      var data = event.data;
      if (!data || data.type !== 'TASK_RUN_HOSTS_SELECTED') { return; }
      applySelection(data.payload.taskId, data.payload);
    });

    api('/api/modules').then(function (res) {
      modules = res.modules || [];
      modules.forEach(function (m) { moduleMap[m.name] = m; });
      tasks.forEach(function (task) {
        if (!Array.isArray(task.operations)) { task.operations = []; }
        task.operations.forEach(function (op) {
          var tpl = templateFor(op.module);
          if (!op.config_text || !op.config_text.trim() || op.config_text.trim() === FALLBACK_TEMPLATE.trim()) {
            op.config_text = tpl;
          }
        });
      });
      renderTasks();
    }).catch(function (e) {
      toast(e.message, true);
      renderTasks();
    });

    setStatusUI();
    tasks.forEach(function (task) { consumeSelection(task.id); });
    renderTasks();
  }

  function initHostsPage() {
    var init = window.TASK_RUN_INIT || {};
    var taskId = init.task_id || new URLSearchParams(window.location.search).get('task_id') || '';
    var existing = {};
    try { existing = JSON.parse(localStorage.getItem('task_run_selection_' + taskId) || '{}'); } catch (e) { existing = {}; }

    function syncAllState() {
      var all = $('input[data-group="ALL"]');
      if (!all) { return; }
      var isAll = all.checked;
      $$('input[data-host]').forEach(function (cb) {
        cb.disabled = isAll;
        if (isAll) { cb.checked = false; }
      });
      $$('input[data-group]').forEach(function (cb) {
        if (cb === all) { return; }
        cb.disabled = isAll;
        if (isAll) { cb.checked = false; }
      });
      syncSelectAllState();
    }

    function syncSelectAllState() {
      var box = $('#selectAllHosts');
      if (!box) { return; }
      var all = $('input[data-group="ALL"]');
      var isAll = all && all.checked;
      var hosts = $$('input[data-host]');
      box.disabled = isAll || hosts.length === 0;
      box.checked = false;
      box.indeterminate = false;
      if (isAll || !hosts.length) { return; }
      var checked = hosts.filter(function (cb) { return cb.checked; }).length;
      if (checked === hosts.length) { box.checked = true; }
      else if (checked > 0) { box.indeterminate = true; }
    }

    function renderGroups(groups) {
      var box = $('#groupList');
      var allChecked = (existing.groups || []).indexOf('ALL') >= 0;
      var allHtml = '<label class="tr-chip"><input type="checkbox" data-group="ALL"' + (allChecked ? ' checked' : '') + '> ALL（全部主机）</label>';
      if (!groups.length) {
        box.innerHTML = allHtml + '<span class="tr-muted">群组未加载或暂无群组；ALL 不依赖群组文件。</span>';
        syncAllState();
        updateSelected();
        return;
      }
      box.innerHTML = allHtml + groups.map(function (group) {
        var checked = (existing.groups || []).indexOf(group.name) >= 0;
        var title = group.members.join(', ');
        return '<label class="tr-chip" title="' + esc(title) + '">' +
          '<input type="checkbox" data-group="' + esc(group.name) + '"' + (checked ? ' checked' : '') + '> ' +
          esc(group.name) + ' <span class="tr-muted">' + group.count + '</span></label>';
      }).join('');
      syncAllState();
      updateSelected();
    }

    function renderHosts(hosts, startIndex) {
      var checkedHosts = {};
      var offset = startIndex || 0;
      (existing.hosts || []).forEach(function (h) { checkedHosts[h.hostname] = true; });
      var rows = hosts.map(function (host, index) {
        return '<label class="tr-line">' +
          '<div class="tr-cell"><input type="checkbox" data-host="' + esc(host.hostname) + '" data-ip="' + esc(host.ip) + '"' + (checkedHosts[host.hostname] ? ' checked' : '') + '> <span class="tr-muted">' + (offset + index + 1) + '</span></div>' +
          '<div class="tr-cell">' + esc(host.hostname) + '</div>' +
          '<div class="tr-cell">' + esc(host.ip) + '</div>' +
          '<div class="tr-cell">' + esc(host.username) + '</div>' +
          '<div class="tr-cell">' + esc(host.connect_type) + '</div>' +
          '<div class="tr-cell">' + esc(host.source_file) + '</div>' +
        '</label>';
      }).join('');
      $('#hostRows').innerHTML = rows || '<div class="tr-cell">未找到匹配的主机</div>';
      syncAllState();
      updateSelected();
    }

    function updateSelected() {
      var hosts = $$('input[data-host]:checked').map(function (cb) {
        return { hostname: cb.dataset.host, ip: cb.dataset.ip };
      });
      var groups = $$('input[data-group]:checked').map(function (cb) { return cb.dataset.group; });
      var chips = hosts.map(function (h) { return '<span class="tr-chip">' + esc(h.hostname) + ' · ' + esc(h.ip) + '</span>'; });
      chips = chips.concat(groups.map(function (g) {
        if (g === 'ALL') { return '<span class="tr-chip">ALL · 全部主机</span>'; }
        return '<span class="tr-chip">group: ' + esc(g) + '</span>';
      }));
      $('#selectedList').innerHTML = chips.length ? chips.join('') : '<span class="tr-muted">尚未选择主机</span>';
      $('#selectedCount').textContent = hosts.length + groups.length + ' 项已选';
    }

    var currentPage = 1;
    var PAGE_SIZE_OPTIONS = [50, 100, 200, 500, 1000];
    var savedPageSize = Number(localStorage.getItem('task_run_hosts_page_size'));
    var pageSize = PAGE_SIZE_OPTIONS.indexOf(savedPageSize) >= 0 ? savedPageSize : 100;

    function renderPager(res) {
      var box = $('#hostPager');
      if (!box) { return; }
      var pages = res.pages || 1;
      var page = res.page || 1;
      var sizeOptions = PAGE_SIZE_OPTIONS.map(function (n) {
        return '<option value="' + n + '"' + (n === pageSize ? ' selected' : '') + '>' + n + '</option>';
      }).join('');
      box.innerHTML = '<button data-page="' + (page - 1) + '"' + (page <= 1 ? ' disabled' : '') + '>上一页</button>' +
        '<span class="tr-muted">第 ' + page + ' / ' + pages + ' 页 · 每页</span>' +
        '<select id="pageSizeSelect" class="ff-select" style="width:auto;padding:3px 6px;">' + sizeOptions + '</select>' +
        '<span class="tr-muted">条</span>' +
        '<button data-page="' + (page + 1) + '"' + (page >= pages ? ' disabled' : '') + '>下一页</button>';
    }

    async function search(targetPage) {
      if (targetPage) { currentPage = targetPage; }
      try {
        var res = await api('/api/hosts/search?q=' + encodeURIComponent($('#hostSearch').value) +
          '&page=' + currentPage + '&page_size=' + pageSize);
        renderHosts(res.hosts || [], (currentPage - 1) * pageSize);
        $('#hostCount').textContent = '查询到 ' + (res.total || 0) + ' 台';
        renderPager(res);
      } catch (e) { toast(e.message, true); }
    }

    $('#hostSearch').addEventListener('keydown', function (event) { if (event.key === 'Enter') { search(1); } });
    $('#searchBtn').addEventListener('click', function () { search(1); });
    $('#hostPager').addEventListener('click', function (event) {
      var btn = event.target.closest('button[data-page]');
      if (!btn || btn.disabled) { return; }
      search(Number(btn.dataset.page));
    });
    $('#selectAllHosts').addEventListener('change', function (event) {
      var checked = event.target.checked;
      $$('input[data-host]').forEach(function (cb) { cb.checked = checked; });
      updateSelected();
    });
    $('#hostRows').addEventListener('change', function () { syncSelectAllState(); updateSelected(); });
    $('#groupList').addEventListener('change', function () { syncAllState(); updateSelected(); });
    $('#hostPager').addEventListener('change', function (event) {
      if (!event.target || event.target.id !== 'pageSizeSelect') { return; }
      var next = Number(event.target.value);
      if (PAGE_SIZE_OPTIONS.indexOf(next) < 0 || next === pageSize) { return; }
      pageSize = next;
      localStorage.setItem('task_run_hosts_page_size', String(pageSize));
      search(1);
    });

    $('#clearBtn').addEventListener('click', function () {
      $$('input[data-host]').forEach(function (cb) { cb.checked = false; });
      $$('input[data-group]').forEach(function (cb) { cb.checked = false; });
      syncAllState();
      updateSelected();
    });

    $('#confirmBtn').addEventListener('click', function () {
      var hosts = $$('input[data-host]:checked').map(function (cb) {
        return { hostname: cb.dataset.host, ip: cb.dataset.ip };
      });
      var groups = $$('input[data-group]:checked').map(function (cb) { return cb.dataset.group; });
      var payload = { taskId: taskId, hosts: hosts, groups: groups };
      localStorage.setItem('task_run_selection_' + taskId, JSON.stringify(payload));
      if (window.opener) {
        window.opener.postMessage({ type: 'TASK_RUN_HOSTS_SELECTED', payload: payload }, window.location.origin);
        window.close();
      } else {
        window.location.href = '/';
      }
    });

    $('#backBtn').addEventListener('click', function () { window.location.href = '/'; });

    api('/api/groups').then(function (res) { renderGroups(res.groups || []); }).catch(function (e) { toast(e.message, true); });
    search();
  }

  var page = document.body.dataset.page;
  var page = document.body.dataset.page;
  if (page === 'config') { initConfigPage(); }
  if (page === 'hosts') { initHostsPage(); }
})();
