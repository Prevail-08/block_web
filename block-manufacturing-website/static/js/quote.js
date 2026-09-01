(function () {
  var form = document.getElementById('quote-form');
  if (!form) return;
  form.addEventListener('submit', function (e) {
    var required = ['name', 'email', 'phone', 'delivery_address'];
    var missing = required.filter(function (n) {
      var el = form.elements[n];
      return !el || !el.value.trim();
    });
    if (missing.length) { e.preventDefault(); alert('Please fill in: ' + missing.join(', ')); return; }
    var email = form.elements['email'].value.trim();
    if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) { e.preventDefault(); alert('Please enter a valid email address.'); return; }
    var btn = form.querySelector('button[type="submit"]');
    if (btn) { btn.disabled = true; btn.textContent = 'Submitting...'; }
  });
})();
