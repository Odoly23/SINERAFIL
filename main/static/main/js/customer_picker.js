/* Pilih kliente ho buka (naran/telefone/matrikula) + kliente foun lalais. Dispatch 'customer:change'. */
(function () {
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (m) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]; }); }

  function init(box) {
    var url = box.dataset.search;
    var id = box.querySelector('.cp-id'), flag = box.querySelector('.cp-new-flag');
    var finder = box.querySelector('.cp-finder'), selected = box.querySelector('.cp-selected'),
        search = box.querySelector('.cp-search'), results = box.querySelector('.cp-results'),
        newBox = box.querySelector('.cp-new'), newName = box.querySelector('[name=new_customer_name]'),
        newPhone = box.querySelector('[name=new_customer_phone]');
    var timer;

    function fire(customer, isNew, match) {
      box.dispatchEvent(new CustomEvent('customer:change', { bubbles: true, detail: { customer: customer, isNew: isNew, match: match || null } }));
    }
    function show(el, on) { el.classList[on ? 'remove' : 'add']('d-none'); }

    function choose(c, match) {
      id.value = c.id; flag.value = '';
      selected.querySelector('.cp-name').textContent = c.name;
      selected.querySelector('.cp-phone').textContent = c.phone || '';
      show(selected, true); show(finder, false); show(newBox, false);
      results.style.display = 'none'; search.value = '';
      fire(c, false, match);
    }
    function startNew(text) {
      id.value = ''; flag.value = '1';
      text = (text || '').trim();
      if (text) { if (/^[0-9+ ()-]{6,}$/.test(text)) { newPhone.value = text; } else { newName.value = text; } }
      show(selected, false); show(finder, false); show(newBox, true);
      results.style.display = 'none'; search.value = '';
      fire(null, true); newName.focus();
    }
    function reset() {
      id.value = ''; flag.value = '';
      show(selected, false); show(newBox, false); show(finder, true);
      fire(null, false); search.focus();
    }

    function load(q) {
      fetch(url + '?q=' + encodeURIComponent(q || ''), { credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          results.innerHTML = '';
          d.results.forEach(function (c) {
            var a = document.createElement('a');
            a.href = '#'; a.className = 'list-group-item list-group-item-action py-2';
            var eq = c.equipments.map(function (e) {
              var hit = c.match_equipment === e.id ? ' cp-hit' : '';
              return '<span class="badge badge-light border mr-1' + hit + '">' + esc(e.label) + '</span>';
            }).join('');
            a.innerHTML = '<strong>' + esc(c.name) + '</strong> <small class="text-muted">' + esc(c.phone || 'telefone la iha') + '</small><br>' + (eq || '<small class="text-muted">Seidauk iha ekipamentu</small>');
            a.addEventListener('click', function (ev) { ev.preventDefault(); choose(c, c.match_equipment); });
            results.appendChild(a);
          });
          var q2 = (search.value || '').trim();
          var n = document.createElement('a');
          n.href = '#'; n.className = 'list-group-item list-group-item-action py-2 text-maroon';
          n.innerHTML = '<i class="fa fa-user-plus"></i> <strong>Kliente foun' + (q2 ? ': "' + esc(q2) + '"' : '') + '</strong>';
          n.addEventListener('click', function (ev) { ev.preventDefault(); startNew(q2); });
          results.appendChild(n);
          results.style.display = 'block';
        });
    }

    search.addEventListener('focus', function () { load(search.value.trim()); });
    search.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { load(search.value.trim()); }, 200); });
    box.querySelector('.cp-clear').addEventListener('click', reset);
    box.querySelector('.cp-new-btn').addEventListener('click', function () { startNew(search.value); });
    box.querySelector('.cp-cancel-new').addEventListener('click', reset);
    document.addEventListener('click', function (e) { if (!box.contains(e.target)) results.style.display = 'none'; });

    // estadu inísiu (edita / re-render ho erru)
    if (id.value) {
      fetch(url + '?q=' + encodeURIComponent(selected.querySelector('.cp-name').textContent), { credentials: 'same-origin' })
        .then(function (r) { return r.json(); })
        .then(function (d) { var c = d.results.filter(function (x) { return String(x.id) === id.value; })[0]; fire(c || { id: +id.value, equipments: [] }, false); });
    } else if (flag.value === '1') { fire(null, true); }
  }

  document.querySelectorAll('.customer-picker').forEach(init);
})();
