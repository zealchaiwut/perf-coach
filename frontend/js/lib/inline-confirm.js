/* #2114 Inline confirm row. Replaces window.confirm / window.prompt on the Training screens.
   V2InlineConfirm.ask(host, { message, yes, no, input, danger }, onYes(value)) */
(function () {
  'use strict';
  function css() {
    if (document.getElementById('v2-inline-confirm-css')) return;
    var st = document.createElement('style');
    st.id = 'v2-inline-confirm-css';
    st.textContent = '.v2-inline-confirm{display:flex;align-items:center;gap:8px;flex-wrap:wrap;font-size:13px;font-weight:600;padding:8px 0;width:100%}';
    document.head.appendChild(st);
  }

  function ask(host, opts, onYes) {
    if (!host) return null;
    css();
    var old = host.querySelector('.v2-inline-confirm');
    if (old) old.remove();
    var row = document.createElement('div');
    row.className = 'v2-inline-confirm';
    row.setAttribute('role', 'alert');
    var msg = document.createElement('span');
    msg.textContent = opts.message || 'Are you sure?';
    row.appendChild(msg);
    var inp = null;
    if (opts.input != null) {
      inp = document.createElement('input');
      inp.className = 'rv-input';
      inp.setAttribute('aria-label', opts.message || 'Value');
      inp.value = opts.input;
      row.appendChild(inp);
    }
    var yes = document.createElement('button');
    yes.type = 'button';
    yes.className = 'rv-btn ' + (opts.danger === false ? 'rv-btn--primary' : 'rv-btn--danger');
    yes.setAttribute('data-ic', 'yes');
    yes.textContent = opts.yes || 'Yes';
    var no = document.createElement('button');
    no.type = 'button';
    no.className = 'rv-btn rv-btn--secondary';
    no.setAttribute('data-ic', 'no');
    no.textContent = opts.no || 'Keep';
    row.appendChild(yes);
    row.appendChild(no);
    yes.onclick = function () { var v = inp ? inp.value.trim() : true; row.remove(); onYes(v); };
    no.onclick = function () { row.remove(); if (opts.onNo) opts.onNo(); };
    host.appendChild(row);
    (inp || no).focus();
    return row;
  }
  window.V2InlineConfirm = { ask: ask };
})();
