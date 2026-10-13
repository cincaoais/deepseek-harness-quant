/* 深色侧边栏（StyleKit Linear Style）
   Sidebar: 256px, bg #111114, nav labels #a1a1aa,
   active item: #5e6ad2 left border + rgba(94,106,210,.2)→#1c1c22 bg.
   底部：各市场数据日（/api/markets/overview） */
(function () {
  var ITEMS = [
    { id: 'portal',   label: '门户',   ic: 'home',     url: '/' },
    { id: 'pitch',    label: '决策',   ic: 'target',   url: '/pitch' },
    { id: 'holdings', label: '持仓',   ic: 'bar',      url: '/holdings' },
    { id: 'factors',  label: '因子',   ic: 'molecule', url: '/factors' },
    { id: 'backtest', label: '回测',   ic: 'chart',    url: '/backtest' },
    { id: 'data',     label: '数据',   ic: 'db',       url: '/data' },
    { id: 'control',  label: '控制',   ic: 'cpu',      url: '/control' }
  ];

  window.LW = window.LW || {};
  LW.sidebar = {
    render: function (elId, opts) {
      var el = document.getElementById(elId);
      if (!el) return;
      var IC = LW.icons || {};
      var active = (opts && opts.active) || 'portal';
      var html =
        '<div class="sb">' +
          '<div class="sb-brand" title="Deepseek HARNESS Quant">' +
            '<span class="sb-brand-text">Deepseek HARNESS <span style="font-weight:400">Quant</span></span>' +
          '</div>' +
          '<nav class="sb-nav">' +
            ITEMS.map(function (it) {
              var cls = it.id === active ? 'sb-item active' : 'sb-item';
              return '<a class="' + cls + '" href="' + it.url + '">' + (IC[it.ic] || '') + it.label + '</a>';
            }).join('') +
          '</nav>' +
          '<div class="sb-foot" id="' + elId + '-foot"><span class="sb-mini">数据日 …</span></div>' +
        '</div>';
      el.innerHTML = html;
      // ★2026-08-16 构建模式徽章：/api/build_mode 返回 dev 时显示「DEV 开发版」（release/失败隐藏）
      LW.api.get('/api/build_mode').then(function (bm) {
        var badge = document.getElementById(elId + '-devbadge');
        if (!badge) return;
        if (bm && bm.mode === 'dev') {
          badge.style.display = 'inline-block';
          badge.title = bm.hint || '内部测试构建，非公测发布版';
        }
      }).catch(function () {});
      LW.api.get('/api/markets/overview').then(function (d) {
        var f = document.getElementById(elId + '-foot');
        if (!f) return;
        f.innerHTML = ((d && d.results) || []).map(function (m) {
          return '<span class="sb-mini">' + m.id + ' ' + (m.data.last_date || '—') +
            (m.data.is_current ? '' : ' <span style="color:#f59e0b">stale</span>') + '</span>';
        }).join('');
      }).catch(function () {});
    }
  };
})();

/* ★2026-08-15 可调宽度侧栏：拖拽右侧手柄调宽（200-420px），宽度记忆 localStorage，
   --sb-w 联动 .sb 宽度 与 body 左偏移（app.css 同源变量） */
(function () {
  var KEY = 'quant.sb.w';
  var MIN = 200, MAX = 420, DEF = 256;
  function applyW(px) {
    var v = Math.max(MIN, Math.min(MAX, px));
    document.documentElement.style.setProperty('--sb-w', v + 'px');
    try { localStorage.setItem(KEY, String(v)); } catch (e) {}
    return v;
  }
  function initResize() {
    var sb = document.querySelector('.sb');
    if (!sb) return;
    var saved = null;
    try { saved = parseInt(localStorage.getItem(KEY), 10); } catch (e) {}
    if (saved && saved >= MIN && saved <= MAX) applyW(saved);
    var handle = document.createElement('div');
    handle.className = 'sb-resize';
    handle.title = '拖拽调整侧栏宽度';
    sb.appendChild(handle);
    handle.addEventListener('mousedown', function (ev) {
      ev.preventDefault();
      var startX = ev.clientX;
      var startW = sb.getBoundingClientRect().width;
      handle.classList.add('dragging');
      document.body.style.cursor = 'col-resize';
      document.body.style.userSelect = 'none';
      function move(e2) { applyW(startW + (e2.clientX - startX)); }
      function up() {
        handle.classList.remove('dragging');
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
        document.removeEventListener('mousemove', move);
        document.removeEventListener('mouseup', up);
      }
      document.addEventListener('mousemove', move);
      document.addEventListener('mouseup', up);
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initResize);
  else initResize();
})();

/* ★2026-08-15 侧栏折叠：折叠后右侧内容区全屏（body.sb-collapsed → padding-left:0 + 侧栏移出），
   brand 行折叠按钮 + 悬浮展开按钮，状态记忆 localStorage（quant.sb.collapsed）
   ★2026-08-16 重构：①幂等（同状态直接返回，不重复触发）②不覆盖 --sb-w（宽度记忆永不被破坏）
   ③内容区 padding 与侧栏 transform 同速过渡（动画同步流畅）④动画期间忽略再次点击（busy 锁） */
(function () {
  var COLL = 'quant.sb.collapsed';
  var busy = false;
  function setCollapsed(c) {
    c = !!c;
    if (busy) return;                                   // 动画中忽略重复触发
    if (document.body.classList.contains('sb-collapsed') === c) return;  // 幂等
    busy = true;
    document.body.classList.toggle('sb-collapsed', c);
    try { localStorage.setItem(COLL, c ? '1' : '0'); } catch (e) {}
    var open = document.getElementById('sb-toggle-open');
    if (open) open.style.display = c ? 'flex' : 'none';
    setTimeout(function () { busy = false; }, 260);     // 与 CSS transition .22s 对齐
  }
  function initFold() {
    var sb = document.querySelector('.sb');
    if (!sb) return;
    var brand = sb.querySelector('.sb-brand');
    if (brand) {
      var foldBtn = document.createElement('button');
      foldBtn.className = 'sb-fold-btn';
      foldBtn.title = '折叠侧栏（内容区全屏）';
      foldBtn.innerHTML = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none"><path d="M15 6l-6 6 6 6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      foldBtn.addEventListener('click', function () { setCollapsed(true); });
      brand.appendChild(foldBtn);
    }
    var open = document.getElementById('sb-toggle-open');
    if (!open) {
      open = document.createElement('button');
      open.id = 'sb-toggle-open';
      open.className = 'sb-toggle-open';
      open.title = '展开侧栏';
      open.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none"><path d="M9 6l6 6-6 6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
      open.addEventListener('click', function () { setCollapsed(false); });
      document.body.appendChild(open);
    }
    var saved = null;
    try { saved = localStorage.getItem(COLL); } catch (e) {}
    // 初始恢复直接应用（不经过 busy 锁，避免首帧闪烁）
    busy = true;
    document.body.classList.toggle('sb-collapsed', saved === '1');
    open.style.display = saved === '1' ? 'flex' : 'none';
    setTimeout(function () { busy = false; }, 260);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initFold);
  else initFold();
})();
