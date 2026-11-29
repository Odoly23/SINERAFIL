/* Rejistu reparasaun motór-nian: buka plaka/naran motór (ka kliente) ka hakerek motór foun de'it. */
(function () {
  var box = document.querySelector('.motor-finder');
  if (!box) return;
  var url = box.dataset.url;
  var q = function (s) { return box.querySelector(s); };
  var eqId = q('.mf-equipment'), cuId = q('.mf-customer'), flag = q('.mf-new-flag');
  var selected = q('.mf-selected'), pick = q('.mf-pick'), newInfo = q('.mf-newinfo'), newCust = q('.mf-newcust'),
      finder = q('.mf-finder'), search = q('.mf-search'), results = q('.mf-results'), chips = q('.mf-chips');
  var newEq = document.getElementById('new-equipment');
  var nameIn = document.getElementById('id_new_equipment_name'), plateIn = document.getElementById('id_new_equipment_plate');
  var cName = q('[name=new_customer_name]'), cPhone = q('[name=new_customer_phone]');
  var timer, customerCache = null;

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (m) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]; }); }
  function show(el, on) { el.classList[on ? 'remove' : 'add']('d-none'); }
  function looksLikePlate(t) { return /\d/.test(t) && t.length <= 12 && /^[A-Za-z]{0,4}[ -]?\d[A-Za-z0-9 -]*$/.test(t); }

  function setMode(mode) {
    show(selected, mode === 'motor'); show(pick, mode === 'customer');
    show(newInfo, mode === 'newmotor' || mode === 'newcustomer'); show(newCust, mode === 'newcustomer');
    show(finder, mode === 'search');
    newEq.style.display = (mode === 'newmotor' || mode === 'newcustomer') ? 'block' : 'none';
    results.style.display = 'none';
    box.dataset.mode = mode;
    var lbl = q('.mf-newcust-label');
    if (mode === 'newcustomer') lbl.textContent = 'Kliente foun';
    else lbl.textContent = cuId.value ? (q('.mf-pname').textContent || 'Kliente') : 'Kliente Jerál (otomátiku)';
  }

  function chooseMotor(m) {
    eqId.value = m.id; cuId.value = m.customer.id; flag.value = '';
    q('.mf-motor').textContent = m.name; q('.mf-plate').textContent = m.plate || 'la iha plaka';
    q('.mf-cname').textContent = m.customer.name; q('.mf-cphone').textContent = m.customer.phone || '';
    search.value = ''; setMode('motor');
  }
  function chooseCustomer(c) {
    eqId.value = ''; cuId.value = c.id; flag.value = '';
    q('.mf-pname').textContent = c.name;
    chips.innerHTML = '';
    c.equipments.forEach(function (e) {
      var b = document.createElement('button');
      b.type = 'button'; b.className = 'btn btn-sm btn-light border mr-1 mb-1'; b.textContent = e.label;
      b.addEventListener('click', function () { chooseMotor({ id: e.id, name: e.name, plate: e.plate, customer: { id: c.id, name: c.name, phone: c.phone } }); });
      chips.appendChild(b);
    });
    search.value = ''; setMode('customer');
  }
  function newMotor(text) {
    eqId.value = ''; flag.value = '';
    text = (text || '').trim();
    if (text) { if (looksLikePlate(text)) plateIn.value = text.toUpperCase(); else nameIn.value = text; }
    setMode('newmotor'); (nameIn.value ? plateIn : nameIn).focus();
  }
  function reset() {
    eqId.value = ''; cuId.value = ''; flag.value = ''; search.value = '';
    newEq.querySelectorAll('input').forEach(function (i) { i.value = ''; });
    setMode('search'); search.focus();
  }

  function load(text) {
    fetch(url + '?q=' + encodeURIComponent(text || ''), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (d) {
        results.innerHTML = '';
        function head(t) { var h = document.createElement('div'); h.className = 'list-group-item py-1 bg-light small text-muted font-weight-bold'; h.textContent = t; results.appendChild(h); }
        if (d.motors.length) head(text ? 'MOTÓR' : 'MOTÓR FOUN LIU');
        d.motors.forEach(function (m) {
          var a = document.createElement('a'); a.href = '#'; a.className = 'list-group-item list-group-item-action py-2';
          a.innerHTML = '<span class="badge badge-warning mr-1">' + esc(m.plate || 'la iha plaka') + '</span><strong>' + esc(m.name) + '</strong>' +
            '<br><small class="text-muted"><i class="fa fa-user"></i> ' + esc(m.customer.name) + ' ' + esc(m.customer.phone || '') + '</small>';
          a.addEventListener('click', function (e) { e.preventDefault(); chooseMotor(m); });
          results.appendChild(a);
        });
        if (d.customers.length) head('KLIENTE');
        d.customers.forEach(function (c) {
          var a = document.createElement('a'); a.href = '#'; a.className = 'list-group-item list-group-item-action py-2';
          var eq = c.equipments.map(function (e) { return '<span class="badge badge-light border mr-1">' + esc(e.label) + '</span>'; }).join('');
          a.innerHTML = '<i class="fa fa-user"></i> <strong>' + esc(c.name) + '</strong> <small class="text-muted">' + esc(c.phone || '') + '</small><br>' + (eq || '<small class="text-muted">Seidauk iha motór</small>');
          a.addEventListener('click', function (e) { e.preventDefault(); chooseCustomer(c); });
          results.appendChild(a);
        });
        var t = (search.value || '').trim();
        var n = document.createElement('a'); n.href = '#'; n.className = 'list-group-item list-group-item-action py-2 text-maroon';
        n.innerHTML = '<i class="fa fa-plus-circle"></i> <strong>Motór foun' + (t ? ': "' + esc(t) + '"' : '') + '</strong> <small class="text-muted">(hakerek naran motór de\'it)</small>';
        n.addEventListener('click', function (e) { e.preventDefault(); newMotor(t); });
        results.appendChild(n);
        var k = document.createElement('a'); k.href = '#'; k.className = 'list-group-item list-group-item-action py-2';
        k.innerHTML = '<i class="fa fa-user-plus"></i> Kliente foun' + (t && !looksLikePlate(t) ? ': "' + esc(t) + '"' : '');
        k.addEventListener('click', function (e) {
          e.preventDefault();
          if (t) { if (/^[0-9+ ()-]{6,}$/.test(t)) cPhone.value = t; else if (!looksLikePlate(t)) cName.value = t; }
          flag.value = '1'; cuId.value = ''; eqId.value = ''; search.value = ''; setMode('newcustomer'); nameIn.focus();
        });
        results.appendChild(k);
        results.style.display = 'block';
      });
  }

  search.addEventListener('focus', function () { load(search.value.trim()); });
  search.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(function () { load(search.value.trim()); }, 200); });
  box.querySelectorAll('.mf-clear').forEach(function (b) { b.addEventListener('click', reset); });
  q('.mf-newmotor').addEventListener('click', function () { newMotor(''); });
  q('.mf-addcust').addEventListener('click', function (e) { e.preventDefault(); flag.value = '1'; setMode('newcustomer'); cName.focus(); });
  q('.mf-removecust').addEventListener('click', function (e) { e.preventDefault(); flag.value = ''; cName.value = ''; cPhone.value = ''; setMode('newmotor'); });
  document.addEventListener('click', function (e) { if (!box.contains(e.target)) results.style.display = 'none'; });

  // estadu inísiu (edita / re-render ho erru)
  var mode = box.dataset.mode || 'search';
  if (mode === 'customer' && cuId.value) {
    fetch(url + '?q=' + encodeURIComponent(q('.mf-pname').textContent), { credentials: 'same-origin' })
      .then(function (r) { return r.json(); })
      .then(function (d) { var c = d.customers.filter(function (x) { return String(x.id) === cuId.value; })[0]; if (c) chooseCustomer(c); else setMode('search'); });
  } else { setMode(mode); }
})();
