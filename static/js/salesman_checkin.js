/* Salesman item 8: dukan par GPS check-in. Location sirf "Check in" dabane par li jati hai. */
(function () {
  var root = document.getElementById('smCheckin');
  if (!root) { return; }
  var buttons = document.querySelectorAll('.js-checkin');
  Array.prototype.forEach.call(buttons, function (btn) {
    btn.addEventListener('click', function () {
      var card = btn.closest('.sm-card');
      var msg = card.querySelector('.js-checkin-msg');
      function say(text, good) {
        msg.textContent = text;
        msg.className = 'small mt-1 js-checkin-msg ' + (good ? 'text-success' : 'text-danger');
      }
      if (!navigator.geolocation) { say(root.dataset.noGeo, false); return; }
      btn.disabled = true;
      say(root.dataset.wait, true);
      navigator.geolocation.getCurrentPosition(function (pos) {
        var body = new URLSearchParams({
          lat: pos.coords.latitude, lng: pos.coords.longitude, accuracy: pos.coords.accuracy
        });
        fetch(btn.dataset.url, {
          method: 'POST', body: body, credentials: 'same-origin',
          headers: { 'X-CSRFToken': root.dataset.csrf, 'X-Requested-With': 'XMLHttpRequest' }
        }).then(function (r) {
          return r.json().then(function (j) { return { ok: r.ok, j: j }; });
        }).then(function (x) {
          var good = x.ok && x.j.status === 'verified';
          say(x.j.message || x.j.error || root.dataset.fail, good);
          if (good) { btn.hidden = true; } else { btn.disabled = false; }
        }).catch(function () { say(root.dataset.fail, false); btn.disabled = false; });
      }, function (err) {
        say(err && err.code === 1 ? root.dataset.denied : root.dataset.fail, false);
        btn.disabled = false;
      }, { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 });
    });
  });
})();
