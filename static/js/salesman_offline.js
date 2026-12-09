/* Salesman offline: order queue (IndexedDB) -> ek ek karke server ko */
(function () {
  var box = document.getElementById('sm-queue'), T = box.dataset, SYNC = T.sync, busy = false;
  function db(mode, fn) {
    return new Promise(function (ok, no) {
      var r = indexedDB.open('sm-offline', 1);
      r.onupgradeneeded = function () { r.result.createObjectStore('q', {keyPath: 'uuid'}); };
      r.onerror = no;
      r.onsuccess = function () {
        var tx = r.result.transaction('q', mode), req = fn(tx.objectStore('q'));
        tx.oncomplete = function () { r.result.close(); ok(req.result); };
        tx.onerror = no;
      };
    });
  }
  function all() { return db('readonly', function (s) { return s.getAll(); }).then(function (l) {
    return l.filter(function (o) { return o.uid === +T.uid; }).sort(function (a, b) { return a.at - b.at; }); }); }
  function put(o) { return db('readwrite', function (s) { return s.put(o); }); }
  function del(id) { return db('readwrite', function (s) { return s.delete(id); }); }
  function uuid() {
    return '10000000-1000-4000-8000-100000000000'.replace(/[018]/g, function (c) {
      return (c ^ crypto.getRandomValues(new Uint8Array(1))[0] & 15 >> c / 4).toString(16); });
  }
  function button(text, fn) {
    var b = document.createElement('button');
    b.type = 'button'; b.className = 'btn btn-sm btn-outline-dark ms-2'; b.textContent = text; b.onclick = fn;
    return b;
  }
  function draw() {
    return all().then(function (list) {
      box.innerHTML = ''; box.hidden = !list.length;
      if (!list.length) return;
      var h = document.createElement('div');
      h.textContent = T.waiting + ' ' + list.length;
      h.appendChild(button(T.retry, function () { sync(true); }));
      box.appendChild(h);
      list.forEach(function (o) {
        var d = document.createElement('div');
        d.className = 'small mt-1';
        d.textContent = o.shop + (o.error ? ': ' + o.error : '');
        d.appendChild(button(T.remove, function () { if (confirm(T.confirm)) del(o.uuid).then(draw); }));
        box.appendChild(d);
      });
    });
  }
  function call(opts) {
    var c = new AbortController(); setTimeout(function () { c.abort(); }, 20000);
    opts.signal = c.signal; opts.cache = 'no-store';
    return fetch(SYNC, opts);
  }
  /* retry=true: reject hue order bhi dobara. Return: {uuid: order page url} */
  function sync(retry) {
    var done = {};
    if (busy) return Promise.resolve(done);
    busy = true;
    return call({}).then(function (r) { return r.json(); }).then(function (me) {
      if (me.uid !== +T.uid) return;
      return all().then(function (list) {
        return list.filter(function (o) { return retry || !o.error; }).reduce(function (p, o) {
          return p.then(function () {
            return call({method: 'POST', headers: {'X-CSRFToken': me.token}, body: JSON.stringify(o)})
              .then(function (r) {
                if (r.status !== 200 && r.status !== 400) return;   // baad mein dobara
                return r.json().then(function (j) {
                  if (j.ok) { done[o.uuid] = j.url; return del(o.uuid); }
                  o.error = j.error; return put(o);
                });
              });
          });
        }, Promise.resolve());
      });
    }).catch(function () {}).then(function () { busy = false; return draw().then(function () { return done; }); });
  }
  window.smQueue = function (order) {
    order.uuid = uuid(); order.uid = +T.uid; order.at = Date.now();
    var d = new Date();
    order.note = ((order.note || '') + ' [phone: ' + d.toLocaleString('en-GB') + ']').trim().slice(-300);
    return put(order).then(function () { return sync(false); }).then(function (done) {
      if (done[order.uuid]) location.href = done[order.uuid];
      else { alert(T.saved); draw(); }
    });
  };
  if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/serviceworker.js', {scope: '/'});
    navigator.serviceWorker.ready.then(function () {   // offline ke liye pehle se save
      if (navigator.onLine) { fetch(T.page); fetch(T.data); }
    });
  }
  window.addEventListener('online', function () { sync(false); });
  draw(); sync(false);
})();
