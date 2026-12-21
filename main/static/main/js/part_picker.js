/* Spare Parts Usage: buka pesa, hatudu stock no badge STOCK HOTU; kuantidade la bele liu stock. */
(function () {
  var box = document.getElementById('part-picker');
  if (!box) return;
  var url = box.dataset.search;
  var $ = function (id) { return document.getElementById(id); };
  var search = $('part-search'), results = $('part-results'), hidden = $('id_part'),
      qty = $('id_quantity'), btn = $('add-part-btn'), info = $('part-info'), warn = $('part-warn'),
      price = $('id_unit_price');
  var selected = null, timer;

  function esc(s) { return String(s).replace(/[&<>"']/g, function (m) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]; }); }
  function badge(p) {
    if (p.out) return '<span class="badge badge-danger">STOCK HOTU</span>';
    if (p.low) return '<span class="badge badge-warning">Stock ' + p.stock + ' (mínimu)</span>';
    return '<span class="badge badge-success">Stock ' + p.stock + '</span>';
  }

  function load(q) {
    fetch(url + '?q=' + encodeURIComponent(q || ''), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        results.innerHTML = '';
        if (!d.results.length) { results.innerHTML = '<div class="list-group-item text-muted py-2">Pesa la hetan.</div>'; }
        d.results.forEach(function (p) {
          var a = document.createElement('a');
          a.href = '#';
          a.className = 'list-group-item list-group-item-action py-2 d-flex justify-content-between align-items-center' + (p.out ? ' part-out' : '');
          a.innerHTML = '<span>' + esc(p.name) + '<br><small class="text-muted">' + esc(p.sku) + ' · $ ' + esc(p.price) + '</small></span>' + badge(p);
          a.addEventListener('click', function (e) {
            e.preventDefault();
            if (p.out) { warn.textContent = 'Stock "' + p.name + '" Stock hotu — la bele uza. Admin tenke Update Stock dahuluk.'; warn.style.display = 'block'; return; }
            choose(p);
          });
          results.appendChild(a);
        });
        results.style.display = 'block';
      });
  }

  function choose(p) {
    selected = p; hidden.value = p.id; search.value = '';
    results.style.display = 'none';
    info.innerHTML = '<strong>' + esc(p.name) + '</strong> <small class="text-muted">(' + esc(p.sku) + ')</small> ' + badge(p);
    info.style.display = 'block';
    qty.max = p.stock; qty.value = 1; price.placeholder = p.price;
    check(); qty.focus();
  }

  function check() {
    var q = parseInt(qty.value, 10) || 0;
    warn.style.display = 'none';
    if (!selected) { btn.disabled = true; return; }
    if (q <= 0) { btn.disabled = true; return; }
    if (q > selected.stock) {
      warn.textContent = 'Stock falta! Iha ' + selected.stock + ' de\'it, presiza ' + q + '.';
      warn.style.display = 'block'; btn.disabled = true; return;
    }
    btn.disabled = false;
  }

  search.addEventListener('focus', function () { load(search.value); });
  search.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { load(search.value.trim()); }, 200); });
  qty.addEventListener('input', check);
  document.addEventListener('click', function (e) { if (!e.target.closest('#part-picker')) results.style.display = 'none'; });
  btn.disabled = true;
})();
