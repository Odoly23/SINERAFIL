/* Register New Repair: ekipamentu tuir kliente ne'ebé hili; mamuk = ekipamentu foun (hakerek iha kraik). */
(function () {
  var box = document.querySelector('.customer-picker');
  var sel = document.getElementById('id_equipment');
  var newEq = document.getElementById('new-equipment');
  if (!box || !sel || !newEq) return;
  var eqRow = document.getElementById('div_id_equipment');
  var FIRST = '+ Ekipamentu foun (hakerek iha kraik)';

  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (m) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]; }); }
  function toggle() { newEq.style.display = sel.value ? 'none' : 'block'; }

  function fill(list, preferred) {
    var keep = preferred || sel.value;
    sel.innerHTML = '<option value="">' + FIRST + '</option>' + list.map(function (e) {
      return '<option value="' + e.id + '">' + esc(e.label) + '</option>';
    }).join('');
    if (keep && sel.querySelector('option[value="' + keep + '"]')) sel.value = keep;
    else if (list.length === 1) sel.value = list[0].id;      // kliente ho ekipamentu ida de'it: hili automátiku
    else sel.value = '';
    toggle();
  }

  box.addEventListener('customer:change', function (e) {
    var d = e.detail;
    if (d.isNew) { eqRow.style.display = 'none'; sel.innerHTML = '<option value=""></option>'; sel.value = ''; toggle(); }
    else if (d.customer) { eqRow.style.display = ''; fill(d.customer.equipments || [], d.match); }
    else { eqRow.style.display = 'none'; sel.innerHTML = '<option value=""></option>'; sel.value = ''; newEq.style.display = 'none'; }
  });
  sel.addEventListener('change', toggle);
  toggle();
})();
