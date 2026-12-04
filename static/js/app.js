/* Praxissuche – gemeinsame Helfer */
(function () {
    'use strict';

    // ---- Bestaetigungsdialog: <form data-confirm="Text" data-confirm-button="Löschen"> ----
    var modalEl = document.getElementById('confirmModal');
    var pendingForm = null;
    if (modalEl) {
        var modal = new bootstrap.Modal(modalEl);
        document.addEventListener('submit', function (ev) {
            var form = ev.target;
            if (!form.matches('form[data-confirm]') || form.dataset.confirmed === '1') return;
            ev.preventDefault();
            pendingForm = form;
            document.getElementById('confirmModalText').textContent = form.dataset.confirm;
            var ok = document.getElementById('confirmModalOk');
            ok.textContent = form.dataset.confirmButton || 'Löschen';
            ok.className = 'btn ' + (form.dataset.confirmClass || 'btn-danger');
            modal.show();
        }, true);
        document.getElementById('confirmModalOk').addEventListener('click', function () {
            if (!pendingForm) return;
            pendingForm.dataset.confirmed = '1';
            modal.hide();
            pendingForm.requestSubmit ? pendingForm.requestSubmit() : pendingForm.submit();
        });
    }

    // ---- Doppeltes Absenden verhindern + Ladeanzeige: <form data-loading> ----
    document.addEventListener('submit', function (ev) {
        var form = ev.target;
        if (ev.defaultPrevented || !form.matches('form[data-loading]')) return;
        if (form.dataset.submitting === '1') { ev.preventDefault(); return; }
        form.dataset.submitting = '1';
        var btn = ev.submitter || form.querySelector('[type=submit]');
        if (btn) {
            // Name/Wert des geklickten Buttons mitsenden (z.B. "save_next")
            if (btn.name) {
                var h = document.createElement('input');
                h.type = 'hidden'; h.name = btn.name; h.value = btn.value || '1';
                form.appendChild(h);
            }
            btn.disabled = true;
            btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>' +
                (btn.dataset.loadingText || 'Wird gespeichert …');
        }
    });

    // ---- Foto verkleinern (max. 2000 px, JPEG); bei Fehlern Originaldatei verwenden ----
    var MAX_PX = 2000;
    function shrinkImage(file) {
        return new Promise(function (resolve) {
            if (!file.type || !/^image\/(jpeg|png)$/.test(file.type)) return resolve(file);
            var url = URL.createObjectURL(file);
            var img = new Image();
            img.onload = function () {
                var scale = Math.min(1, MAX_PX / Math.max(img.width, img.height));
                if (scale === 1 && file.size < 1.5 * 1024 * 1024) { URL.revokeObjectURL(url); return resolve(file); }
                var c = document.createElement('canvas');
                c.width = Math.round(img.width * scale); c.height = Math.round(img.height * scale);
                var ctx = c.getContext('2d');
                ctx.fillStyle = '#fff'; ctx.fillRect(0, 0, c.width, c.height);
                ctx.drawImage(img, 0, 0, c.width, c.height);
                URL.revokeObjectURL(url);
                c.toBlob(function (blob) {
                    if (!blob || blob.size >= file.size) return resolve(file);
                    resolve(new File([blob], file.name.replace(/\.[^.]+$/, '') + '.jpg', { type: 'image/jpeg' }));
                }, 'image/jpeg', 0.85);
            };
            img.onerror = function () { URL.revokeObjectURL(url); resolve(file); };
            img.src = url;
        });
    }

    // ---- Upload-Groesse pruefen (Server-Limit 40 MB) ----
    document.addEventListener('submit', function (ev) {
        var form = ev.target;
        if (form.enctype !== 'multipart/form-data') return;
        var total = 0;
        form.querySelectorAll('input[type=file]').forEach(function (i) {
            Array.prototype.forEach.call(i.files || [], function (f) { total += f.size; });
        });
        if (total > 38 * 1024 * 1024) {
            ev.preventDefault();
            ev.stopImmediatePropagation();
            alert('Die Dateien sind zusammen zu groß (' + Math.round(total / 1048576) + ' MB, max. 38 MB). Bitte weniger oder kleinere Dateien wählen.');
        }
    }, true);

    // ---- Bild-Upload mit Vorschau: <div class="dropzone" data-input="id" data-preview="id" data-max="5"> ----
    document.querySelectorAll('.dropzone[data-input]').forEach(function (zone) {
        var input = document.getElementById(zone.dataset.input);
        var preview = document.getElementById(zone.dataset.preview);
        var info = zone.querySelector('.dropzone-info');
        var max = parseInt(zone.dataset.max || '5', 10);
        if (!input) return;

        zone.addEventListener('click', function () { input.click(); });
        zone.addEventListener('keydown', function (e) {
            if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); input.click(); }
        });
        ['dragenter', 'dragover'].forEach(function (t) {
            zone.addEventListener(t, function (e) { e.preventDefault(); zone.classList.add('dragover'); });
        });
        ['dragleave', 'drop'].forEach(function (t) {
            zone.addEventListener(t, function (e) { e.preventDefault(); zone.classList.remove('dragover'); });
        });
        zone.addEventListener('drop', function (e) {
            if (!e.dataTransfer || !e.dataTransfer.files.length) return;
            var dt = new DataTransfer();
            Array.prototype.slice.call(e.dataTransfer.files).forEach(function (f) { dt.items.add(f); });
            input.files = dt.files;
            input.dispatchEvent(new Event('change'));
        });

        input.addEventListener('change', function (ev) {
            if (!ev.psResized && window.DataTransfer && document.createElement('canvas').toBlob) {
                // Fotos vor dem Upload verkleinern (Handyfotos sind oft 5-12 MB)
                var original = Array.prototype.slice.call(input.files || []).slice(0, max);
                if (info) info.textContent = 'Fotos werden vorbereitet …';
                Promise.all(original.map(shrinkImage)).then(function (shrunk) {
                    var dt = new DataTransfer();
                    shrunk.forEach(function (f) { dt.items.add(f); });
                    input.files = dt.files;
                    var e2 = new Event('change'); e2.psResized = true;
                    input.dispatchEvent(e2);
                });
                return;
            }
            var files = Array.prototype.slice.call(input.files || []);
            if (files.length > max) {
                var dt = new DataTransfer();
                files.slice(0, max).forEach(function (f) { dt.items.add(f); });
                input.files = dt.files;
                files = files.slice(0, max);
                if (info) info.textContent = 'Es werden nur die ersten ' + max + ' Bilder übernommen.';
            } else if (info) {
                info.textContent = files.length ? files.length + ' Datei(en) ausgewählt' : '';
            }
            if (!preview) return;
            preview.querySelectorAll('.thumb.new').forEach(function (el) { el.remove(); });
            files.forEach(function (f) {
                if (!f.type || f.type.indexOf('image/') !== 0) return;
                var div = document.createElement('div');
                div.className = 'thumb new';
                var img = document.createElement('img');
                img.alt = f.name;
                img.src = URL.createObjectURL(f);
                div.appendChild(img);
                preview.appendChild(div);
            });
        });
    });

    // ---- Vorhandene Bilder zum Entfernen markieren ----
    document.querySelectorAll('.thumb input[name=remove_bild]').forEach(function (cb) {
        cb.addEventListener('change', function () {
            cb.closest('.thumb').classList.toggle('marked', cb.checked);
        });
    });

    // ---- Datei-Name bei einfachem Datei-Feld anzeigen ----
    document.querySelectorAll('input[type=file][data-show-name]').forEach(function (input) {
        input.addEventListener('change', function () {
            var target = document.getElementById(input.dataset.showName);
            if (target) target.textContent = input.files.length ? input.files[0].name : '';
        });
    });

    // ---- Einfache Tabellen-/Listen-Suche: <input data-filter="#container" data-filter-items=".row-item"> ----
    document.querySelectorAll('input[data-filter]').forEach(function (input) {
        var container = document.querySelector(input.dataset.filter);
        var selector = input.dataset.filterItems || 'tbody tr';
        var counter = input.dataset.filterCount ? document.querySelector(input.dataset.filterCount) : null;
        function apply() {
            var q = input.value.trim().toLowerCase();
            var visible = 0;
            container.querySelectorAll(selector).forEach(function (row) {
                var show = !q || row.textContent.toLowerCase().indexOf(q) !== -1;
                row.style.display = show ? '' : 'none';
                if (show) visible++;
            });
            if (counter) counter.textContent = visible;
        }
        input.addEventListener('input', apply);
        apply();
    });
})();
