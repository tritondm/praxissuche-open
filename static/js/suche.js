/* Praxissuche – Filter, Sortierung, Kartenansicht */
(function () {
    'use strict';

    var STORE = 'ps-suche-v1';
    var $ = function (id) { return document.getElementById(id); };
    var listEl = $('list');
    var items = Array.prototype.slice.call(listEl.querySelectorAll('.result'));
    var artInputs = Array.prototype.slice.call(document.querySelectorAll('#arten input'));
    var points = JSON.parse($('map-data').textContent || '[]');
    var map = null, markerLayer = null, markersById = {};

    function norm(s) {
        return (s || '').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g, '');
    }
    items.forEach(function (el) { el._search = norm(el.dataset.search); el._arten = el.dataset.arten ? el.dataset.arten.split('|') : []; });

    function readState() {
        return {
            q: $('q').value,
            land: $('land').value,
            nurBerichte: $('nurBerichte').checked,
            arten: artInputs.filter(function (i) { return i.checked; }).map(function (i) { return i.value; }),
            sort: $('sort').value,
            view: $('view-map').checked ? 'map' : 'list'
        };
    }

    function writeState(s) {
        $('q').value = s.q || '';
        $('land').value = s.land || '';
        $('nurBerichte').checked = !!s.nurBerichte;
        artInputs.forEach(function (i) { i.checked = (s.arten || []).indexOf(i.value) !== -1; });
        $('sort').value = s.sort || 'last';
        $(s.view === 'map' ? 'view-map' : 'view-list').checked = true;
    }

    function save(s) { try { sessionStorage.setItem(STORE, JSON.stringify(s)); } catch (e) { /* egal */ } }
    function load() { try { return JSON.parse(sessionStorage.getItem(STORE) || 'null'); } catch (e) { return null; } }

    function sortItems(mode) {
        var sorted = items.slice().sort(function (a, b) {
            if (mode === 'name') return a.dataset.name.localeCompare(b.dataset.name, 'de');
            if (mode === 'reports') return (+b.dataset.berichte - +a.dataset.berichte) || a.dataset.name.localeCompare(b.dataset.name, 'de');
            // zuletzt besucht (leer = ans Ende)
            return (b.dataset.last || '').localeCompare(a.dataset.last || '') || a.dataset.name.localeCompare(b.dataset.name, 'de');
        });
        var frag = document.createDocumentFragment();
        sorted.forEach(function (el) { frag.appendChild(el); });
        listEl.appendChild(frag);
    }

    var lastSort = null;
    function apply() {
        var s = readState();
        save(s);
        var words = norm(s.q).split(/\s+/).filter(Boolean);
        var visibleIds = {};
        var count = 0;

        items.forEach(function (el) {
            var ok = words.every(function (w) { return el._search.indexOf(w) !== -1; }) &&
                (!s.land || el.dataset.land === s.land) &&
                (!s.nurBerichte || +el.dataset.berichte > 0) &&
                (!s.arten.length || s.arten.some(function (a) { return el._arten.indexOf(a) !== -1; }));
            el.classList.toggle('d-none', !ok);
            if (ok) { count++; visibleIds[el.dataset.id] = true; }
        });

        if (s.sort !== lastSort) { sortItems(s.sort); lastSort = s.sort; }

        $('count').textContent = count;
        $('show-results').textContent = count === 1 ? '1 Ergebnis anzeigen' : count + ' Ergebnisse anzeigen';
        var active = (s.land ? 1 : 0) + (s.nurBerichte ? 1 : 0) + s.arten.length;
        $('filter-badge').textContent = active;
        $('filter-badge').classList.toggle('d-none', !active);

        var isMap = s.view === 'map';
        listEl.classList.toggle('d-none', isMap);
        $('map-wrap').classList.toggle('d-none', !isMap);
        $('empty').classList.toggle('d-none', count > 0);
        if (isMap) updateMap(visibleIds);
    }

    function escapeHtml(t) {
        var d = document.createElement('div'); d.textContent = t; return d.innerHTML;
    }

    function updateMap(visibleIds) {
        if (!window.L) return;
        if (!map) {
            map = L.map('map', { scrollWheelZoom: false, minZoom: 3, worldCopyJump: true }).setView([47.3, 11.5], 6);
            L.tileLayer('https://tile.openstreetmap.org/{z}/{x}/{y}.png', {
                maxZoom: 18,
                attribution: '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            }).addTo(map);
            markerLayer = (L.markerClusterGroup ? L.markerClusterGroup({ showCoverageOnHover: false, maxClusterRadius: 45 }) : L.featureGroup()).addTo(map);
            points.forEach(function (p) {
                markersById[p.id] = L.marker([p.lat, p.lng], { title: p.name })
                    .bindPopup('<strong>' + escapeHtml(p.name) + '</strong><br>' + escapeHtml(p.ort) +
                        '<br><a href="/detail/' + p.id + '">Details ansehen →</a>');
            });
        }
        markerLayer.clearLayers();
        var n = 0, layers = [], euro = [];
        Object.keys(markersById).forEach(function (id) {
            if (!visibleIds[id]) return;
            var mk = markersById[id], ll = mk.getLatLng();
            layers.push(mk); n++;
            // Fuer den Kartenausschnitt nur Europa beruecksichtigen (einzelne Ausreisser weltweit)
            if (ll.lat > 34 && ll.lat < 72 && ll.lng > -25 && ll.lng < 45) euro.push(ll);
        });
        if (markerLayer.addLayers) markerLayer.addLayers(layers); else layers.forEach(function (l) { markerLayer.addLayer(l); });
        $('map-count').textContent = n;
        setTimeout(function () {
            map.invalidateSize();
            var pts = euro.length ? euro : layers.map(function (l) { return l.getLatLng(); });
            if (pts.length) map.fitBounds(L.latLngBounds(pts), { padding: [30, 30], maxZoom: 11 });
        }, 50);
    }

    function reset() {
        writeState({ sort: $('sort').value, view: readState().view });
        apply();
    }

    // Zustand wiederherstellen (z.B. nach "Zurück" von der Detailseite)
    var saved = load();
    if (saved) writeState(saved);

    var t = null;
    $('q').addEventListener('input', function () { clearTimeout(t); t = setTimeout(apply, 120); });
    ['land', 'nurBerichte', 'sort', 'view-list', 'view-map'].forEach(function (id) { $(id).addEventListener('change', apply); });
    artInputs.forEach(function (i) { i.addEventListener('change', apply); });
    $('reset').addEventListener('click', reset);
    $('reset2').addEventListener('click', reset);

    apply();
})();
