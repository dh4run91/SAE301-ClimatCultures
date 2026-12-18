/* Contrôleur de la page : une requête de lecture par culture, aucun calcul API.
 * Les filtres, l'incertitude et le comparateur travaillent sur les faits reçus.
 */
(function () {
    'use strict';
    const root = document.getElementById('explorer');
    if (!root)
        return;
    const D = window.ExplorerData, $ = id => document.getElementById('atlas-' + id);
    const state = { payload: null, indicator: null, horizon: null, mode: 'delta', selected: null, region: '', search: '', status: 'all', sort: 'name', compare: false, split: 50, previousMode: 'delta' };
    const cache = new Map();
    let seq = 0, controller = null, lastRequested = null, loadingData = false, loadingMap = true, mapError = false, expanded = false;
    const months = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août', 'septembre', 'octobre', 'novembre', 'décembre'];
    const create = (tag, cls, text) => { const e = document.createElement(tag); if (cls)
        e.className = cls; if (text !== undefined)
        e.textContent = String(text); return e; };
    const text = (id, value) => { $(id).textContent = value ?? '—'; };
    const option = (value, label) => { const e = create('option', '', label); e.value = value; return e; };
    const period = h => `${h.annee_debut}–${h.annee_fin}`;
    const getHorizon = id => state.payload.horizons.find(h => h.id_horizon === id);
    const indicator = () => state.payload.indicateurs.find(i => i.id === state.indicator);
    const ref = () => D.reference(state.payload), proj = () => D.projection(state.payload);
    const summary = (c, mode = state.mode, h = state.horizon) => D.summary(c, state.indicator, h, mode, state.payload);
    const selectionStatus = c => { if (!state.compare)
        return summary(c).status; const a = summary(c, 'value', ref()), b = summary(c, 'value', proj()); return a.status === 'complete' && b.status === 'complete' ? 'complete' : a.count || b.count ? 'partial' : 'missing'; };
    const lowHardware = (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 2) || (navigator.deviceMemory && navigator.deviceMemory <= 2);
    const map = new ExplorerMap.AtlasMap($('map'), $('map-compare'), { gl: root.dataset.maplibre === '1', light: !!lowHardware,
        onSelect: id => selectCommune(id, false), onEngine: (name, light) => { text('engine', name); $('light').setAttribute('aria-pressed', String(light)); $('light').textContent = light ? 'Activer WebGL' : 'Mode léger'; $('light').disabled = state.compare || root.dataset.maplibre !== '1' || name === 'Initialisation WebGL…'; if (root.dataset.maplibre !== '1') {
            $('light').textContent = 'SVG local';
            $('light').title = 'Installer les ressources MapLibre pour activer le rendu WebGL';
        } },
        onNotice: m => { const e = document.querySelector('.atlas-map-footnote'); e.textContent += ' ' + m; },
        onLayers: layers => { $('layer-controls').hidden = !layers.regions && !layers.departements; $('region-lines').parentElement.hidden = !layers.regions; $('department-lines').parentElement.hidden = !layers.departements; $('admin-credit').hidden = !layers.regions && !layers.departements; }
    });
    function updateLoading() { const busy = loadingData || loadingMap; $('map-frame').setAttribute('aria-busy', String(busy)); $('map-loading').hidden = !busy; $('filters').disabled = loadingData || !state.payload; $('refresh').disabled = loadingData; $('compare').disabled = loadingData || !state.payload || mapError; if (!state.payload)
        $('map-subtitle').textContent = loadingData ? 'Chargement des données…' : 'Données non disponibles'; }
    function showError(message) { text('error-text', message); $('error').hidden = false; }
    function clearError() { $('error').hidden = true; }
    async function load(culture = null, force = false) {
        const requestId = ++seq;
        controller?.abort();
        controller = null;
        lastRequested = culture;
        clearError();
        loadingData = true;
        updateLoading();
        try {
            const cached = culture && cache.get(culture);
            let data;
            if (!force && cached && Date.now() - cached.time < 60000) {
                data = cached.data;
            }
            else {
                controller = new AbortController();
                const current = controller;
                const timeout = setTimeout(() => current.abort(), 18000);
                try {
                    const u = new URL(root.dataset.api, location.origin);
                    if (culture)
                        u.searchParams.set('culture', culture);
                    const response = await fetch(u, { signal: current.signal, credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } });
                    const body = await response.json();
                    if (!response.ok)
                        throw Error(body.erreur || 'Lecture des données impossible.');
                    data = body;
                }
                finally {
                    clearTimeout(timeout);
                }
            }
            if (requestId !== seq)
                return;
            if (!Array.isArray(data.communes) || !Array.isArray(data.cultures) || !Array.isArray(data.indicateurs) || !data.indicateurs.length || data.horizons?.length !== 2 || data.modeles?.length !== 2 || !data.horizons.some(h => h.type === 'reference') || !data.horizons.some(h => h.type === 'projection'))
                throw Error('Les dimensions reçues sont incomplètes.');
            cache.set(data.culture, { data, time: Date.now() });
            const initial = !state.payload;
            state.payload = data;
            state.horizon = data.horizons.some(h => h.id_horizon === state.horizon) ? state.horizon : proj();
            state.indicator = data.indicateurs.some(i => i.id === state.indicator) ? state.indicator : data.indicateurs.some(i => i.id === 'gdd') ? 'gdd' : data.indicateurs[0].id;
            if (!data.communes.some(c => c.id_region === state.region))
                state.region = '';
            if (initial)
                state.selected = data.communes.find(c => c.id === '51454')?.id || data.communes[0]?.id || null;
            renderOptions();
            render();
            text('live', `Données de ${data.cultures.find(c => c.id === data.culture)?.nom || data.culture} chargées.`);
        }
        catch (e) {
            if (requestId !== seq)
                return;
            const message = e.name === 'AbortError' ? 'Le chargement a pris trop de temps. Réessayez.' : e.message || 'La lecture des données a échoué.';
            showError(message + (state.payload ? ' La dernière sélection chargée reste affichée.' : ''));
            if (state.payload)
                $('culture').value = state.payload.culture;
        }
        finally {
            if (requestId === seq) {
                loadingData = false;
                controller = null;
                updateLoading();
            }
        }
    }
    function renderOptions() {
        const p = state.payload;
        $('culture').replaceChildren(...p.cultures.map(c => option(c.id, c.nom)));
        $('culture').value = p.culture;
        $('indicator').replaceChildren(...p.indicateurs.map(i => option(i.id, i.nom)));
        $('indicator').value = state.indicator;
        const regions = [...new Map(p.communes.map(c => [c.id_region, c.region]))].sort((a, b) => a[1].localeCompare(b[1], 'fr'));
        $('region').replaceChildren(option('', 'Toutes les régions'), ...regions.map(([id, n]) => option(id, n)));
        $('region').value = state.region;
        const buttons = p.horizons.map(h => { const b = create('button'); b.type = 'button'; b.dataset.horizon = h.id_horizon; b.append(create('span', '', h.type === 'reference' ? 'Période de référence' : 'Projection future'), create('strong', '', period(h))); b.addEventListener('click', () => { state.horizon = h.id_horizon; render(); }); return b; });
        $('horizons').replaceChildren(...buttons);
    }
    function candidates() { return state.payload.communes.filter(c => (!state.region || c.id_region === state.region) && D.matches(c, state.search)); }
    function displayed() { return candidates().filter(c => state.status === 'all' || (state.status === 'complete' ? selectionStatus(c) === 'complete' : selectionStatus(c) !== 'complete')); }
    function selectCommune(id, center) { if (!state.payload || !displayed().some(c => c.id === id))
        return; state.selected = id; render(); const c = state.payload.communes.find(c => c.id === id); if (center && c.coordonnees)
        map.focus(c.coordonnees); text('live', `${c.nom}, commune sélectionnée.`); }
    function renderCommuneOptions(points) { const prev = $('commune').value; $('commune').replaceChildren(option('', 'Sélectionner un point'), ...points.map(c => option(c.id, `${c.nom} · ${c.id}`))); $('commune').value = state.selected || ''; if (!state.selected && points.some(c => c.id === prev))
        $('commune').value = ''; }
    function render() {
        if (!state.payload)
            return;
        const p = state.payload, i = indicator(), area = candidates(), visible = displayed();
        if (state.selected && !visible.some(c => c.id === state.selected))
            state.selected = null;
        const complete = area.filter(c => selectionStatus(c) === 'complete').length, available = area.filter(c => c.coordonnees).length;
        text('kpi-total', p.communes.length);
        text('kpi-complete', `${complete}/${area.length}`);
        text('kpi-coverage', area.length === p.communes.length ? 'périmètre complet' : 'dans les territoires filtrés');
        text('kpi-models', p.modeles.length);
        text('kpi-year', getHorizon(proj()).annee_fin);
        text('kpi-period', `${period(getHorizon(ref()))} · ${period(getHorizon(proj()))}`);
        text('window', `Fenêtre : ${months[i.debut - 1]} à ${months[i.fin - 1]}${i.debut > i.fin ? ' · campagne interannuelle' : ''}.`);
        for (const b of $('mode').querySelectorAll('button'))
            b.setAttribute('aria-pressed', String(b.dataset.mode === state.mode));
        for (const b of $('horizons').querySelectorAll('button')) {
            b.disabled = state.mode === 'delta' || state.compare;
            b.setAttribute('aria-pressed', String(b.disabled || b.dataset.horizon === state.horizon));
        }
        $('compare').setAttribute('aria-pressed', String(state.compare));
        $('split-controls').hidden = !state.compare;
        $('compare-labels').hidden = !state.compare;
        $('divider').hidden = !state.compare;
        $('light').disabled = state.compare || root.dataset.maplibre !== '1' || $('engine').textContent === 'Initialisation WebGL…';
        text('left-label', period(getHorizon(ref())));
        text('right-label', period(getHorizon(proj())));
        text('timeline-note', state.compare ? 'Déplacez la séparation pour comparer les mêmes territoires à la même échelle.' : state.mode === 'delta' ? 'Projection moins référence, calculée séparément pour chaque modèle.' : `Moyennes sur ${period(getHorizon(state.horizon))}, pas une prévision annuelle.`);
        text('map-subtitle', `${visible.filter(c => c.coordonnees).length} point${visible.filter(c => c.coordonnees).length !== 1 ? 's' : ''} affiché${visible.filter(c => c.coordonnees).length !== 1 ? 's' : ''} · ${p.cultures.find(c => c.id === p.culture)?.nom || p.culture}`);
        text('layer-label', state.compare ? 'COMPARAISON DES HORIZONS' : state.mode === 'delta' ? 'ÉVOLUTION · ' + getHorizon(proj()).annee_fin : (state.mode === 'spread' ? 'INCERTITUDE · ' : 'VALEURS · ') + period(getHorizon(state.horizon)));
        const b = D.bounds(p.communes, i.id, state.horizon, state.mode, p);
        const left = visible.map(c => mapPoint(c, state.compare ? summary(c, 'value', ref()) : summary(c), b, state.mode));
        const right = state.compare ? visible.map(c => mapPoint(c, summary(c, 'value', proj()), b, 'value')) : [];
        map.setPoints(left, right);
        if (!mapError)
            $('map-empty').hidden = visible.some(c => c.coordonnees);
        renderLegend(b, i);
        renderCommuneOptions(visible);
        renderFocus();
        renderList(visible, b);
        if (available !== area.length)
            text('map-subtitle', $('map-subtitle').textContent + ' · coordonnées absentes pour ' + (area.length - available) + ' commune(s)');
    }
    function mapPoint(c, s, b, mode) { return { id: c.id, nom: c.nom, coord: c.coordonnees, selected: c.id === state.selected, status: s.status, color: D.color(s, b, mode), text: D.rangeText(s, indicator().symbole, mode) }; }
    function renderLegend(b, i) {
        const titles = { value: 'Valeur de l’indicateur', delta: 'Évolution entre horizons', spread: 'Écart entre modèles' };
        text('legend-title', titles[state.mode]);
        text('legend-unit', b.has ? `${i.symbole} · ${state.mode === 'spread' ? 'amplitude' : 'milieu de fourchette'}` : 'Aucun résultat complet');
        $('gradient').style.background = b.has ? `linear-gradient(90deg,${D.palettes[state.mode].join(',')})` : '#748981';
        if (b.has) {
            text('min', D.number(b.min, state.mode === 'delta'));
            text('mid', D.number((b.min + b.max) / 2, state.mode === 'delta'));
            text('max', D.number(b.max, state.mode === 'delta'));
        }
        else {
            for (const id of ['min', 'mid', 'max'])
                text(id, '—');
        }
    }
    function renderFocus() {
        const p = state.payload, i = indicator(), c = p.communes.find(x => x.id === state.selected);
        $('focus-empty').hidden = !!c;
        $('focus-content').hidden = !c;
        if (!c)
            return;
        text('focus-code', `INSEE ${c.id}`);
        text('focus-name', c.nom);
        text('focus-region', `${c.region} · Dépt. ${c.departement}`);
        const meta = [];
        if (c.altitude !== null && c.altitude !== undefined)
            meta.push(`${D.number(c.altitude)} m · altitude référentiel`);
        if (c.zone)
            meta.push(c.zone);
        if (c.coordonnees)
            meta.push(`${D.number(c.coordonnees[1])}° N · ${D.number(Math.abs(c.coordonnees[0]))}° ${c.coordonnees[0] < 0 ? 'O' : 'E'}`);
        $('focus-meta').replaceChildren(...meta.map(t => create('span', '', t)));
        text('focus-indicator', i.nom);
        const s = summary(c), status = selectionStatus(c), labels = { complete: '2 modèles', partial: 'Partiel', missing: 'Non calculable' };
        text('focus-status', labels[status]);
        $('focus-status').className = 'atlas-data-state ' + status;
        if (state.compare) {
            const a = summary(c, 'value', ref()), b = summary(c, 'value', proj());
            text('focus-value', D.rangeText(b, i.symbole, 'value'));
            text('focus-value-note', `Projection · référence : ${D.rangeText(a, i.symbole, 'value')}.`);
        }
        else {
            text('focus-value', D.rangeText(s, i.symbole, state.mode));
            let note = state.mode === 'delta' ? 'Fourchette des évolutions des deux modèles.' : state.mode === 'spread' ? 'Différence entre le maximum et le minimum des deux simulations.' : `Fourchette · ${period(getHorizon(state.horizon))}.`;
            if (s.status !== 'complete')
                note = 'Fourchette indisponible : les deux modèles doivent être calculables.';
            else if (state.mode === 'delta' && s.range.min < 0 && s.range.max > 0)
                note += ' Les modèles divergent sur le sens de l’évolution.';
            else if (state.mode === 'spread')
                note += ` Valeurs : ${D.rangeText(s, i.symbole, 'value')}.`;
            text('focus-value-note', note);
        }
        text('model-unit', i.symbole);
        const rows = p.modeles.map(m => {
            const a = D.val(c, i.id, ref(), m.id_modele), b = D.val(c, i.id, proj(), m.id_modele), v = D.val(c, i.id, state.horizon, m.id_modele), model = s.models.find(x => x.id === m.id_modele);
            const row = create('div', 'atlas-model-row'), top = create('div');
            top.append(create('span', 'atlas-model-name', m.nom_complet || m.id_modele));
            const val = D.valid(model?.value) ? D.number(model.value, state.mode === 'delta') + ' ' + i.symbole : 'N/C';
            top.append(create('strong', '', state.compare ? (D.valid(b?.valeur) ? D.number(b.valeur) + ' ' + i.symbole : 'N/C') : val));
            row.append(top);
            if (state.mode === 'delta' || state.compare) {
                row.append(create('small', '', `Réf. ${D.number(a?.valeur)} → Proj. ${D.number(b?.valeur)} ${i.symbole}`));
                row.append(create('small', '', `${a?.annees ?? '—'} / ${b?.annees ?? '—'} ${i.debut > i.fin ? 'campagnes' : 'années'} calculées`));
            }
            else {
                row.append(create('small', '', v?.annees ? `${v.annees} ${i.debut > i.fin ? 'campagne(s)' : 'année(s)'} · ${v.date ? 'calcul ' + v.date : 'date non disponible'}` : 'Donnée non calculable'));
            }
            return row;
        });
        $('model-values').replaceChildren(...rows);
        const r = p.horizons.map(h => ({ h, s: summary(c, 'value', h.id_horizon) }));
        const values = r.flatMap(x => x.s.range ? [x.s.range.min, x.s.range.max] : []);
        const min = values.length ? Math.min(...values) : 0, max = values.length ? Math.max(...values) : 0;
        const pos = v => max === min ? 50 : 5 + 90 * (v - min) / (max - min);
        $('range-chart').replaceChildren(...r.map(({ h, s }) => { const row = create('div', 'atlas-range-row ' + h.type), label = create('div', 'atlas-range-label'); label.append(create('span', '', period(h)), create('strong', '', D.rangeText(s, i.symbole, 'value'))); row.append(label); if (s.range) {
            const track = create('div', 'atlas-range-track'), bar = create('i');
            bar.style.left = pos(s.range.min) + '%';
            bar.style.width = Math.max(0, pos(s.range.max) - pos(s.range.min)) + '%';
            track.append(bar);
            track.setAttribute('aria-hidden', 'true');
            row.append(track);
        }
        else
            row.append(create('div', 'atlas-range-missing', 'Deux modèles nécessaires')); return row; }));
        text('description', `${i.description} Fenêtre : ${months[i.debut - 1]} à ${months[i.fin - 1]}.`);
        const culture = p.cultures.find(x => x.id === p.culture);
        let seuil = i.id === 'gdd' && D.valid(culture?.seuil_gdd) ? `Seuil GDD du référentiel : ${D.number(culture.seuil_gdd)} °C·j (ne suffit pas à établir une viabilité globale).` : D.valid(i.seuil) ? `Seuil spécifique de la fenêtre : ${D.number(i.seuil)} °C.` : 'Seuils et règles de calcul : référentiel DATA.';
        if (i.id === 'gdd' && D.valid(culture?.seuil_gdd)) {
            const z = summary(c, 'value', proj());
            if (z.range)
                seuil += ' En projection : ' + (z.range.min >= culture.seuil_gdd ? 'seuil atteint dans les deux modèles.' : z.range.max < culture.seuil_gdd ? 'seuil non atteint dans les deux modèles.' : 'résultats divergents selon le modèle.');
        }
        text('threshold', seuil);
        const link = new URL(root.dataset.analysis, location.origin);
        link.searchParams.set('commune', c.id);
        link.searchParams.set('culture', p.culture);
        $('analysis').href = link.pathname + link.search;
    }
    function renderList(points, b) {
        const list = $('territory-list'), focused = list.contains(document.activeElement) ? document.activeElement.dataset.id : null;
        let sorted = [...points];
        if (state.sort === 'name')
            sorted.sort((a, b) => a.nom.localeCompare(b.nom, 'fr'));
        else
            sorted.sort((a, b) => { const x = summary(a).metric, y = summary(b).metric; if (x === null && y === null)
                return a.nom.localeCompare(b.nom, 'fr'); if (x === null)
                return 1; if (y === null)
                return -1; return state.sort === 'high' ? y - x : x - y; });
        text('count', `${sorted.length} commune${sorted.length !== 1 ? 's' : ''} · ${indicator().nom.toLowerCase()}${state.compare ? ' · deux horizons' : ''}`);
        list.replaceChildren(...sorted.map(c => { const s = summary(c), btn = create('button', 'atlas-territory-card'); btn.type = 'button'; btn.dataset.id = c.id; btn.setAttribute('aria-pressed', String(c.id === state.selected)); const name = create('span', 'atlas-card-city'), dot = create('i', 'atlas-card-dot'); dot.style.background = D.color(s, b, state.mode); name.append(dot, create('span', '', c.nom)); btn.append(name, create('span', 'atlas-card-region', c.region)); if (state.compare) {
            const a = summary(c, 'value', ref()), z = summary(c, 'value', proj());
            btn.append(create('span', 'atlas-card-result', `Réf. ${D.rangeText(a, indicator().symbole, 'value')}`), create('span', 'atlas-small', `Proj. ${D.rangeText(z, indicator().symbole, 'value')}`));
        }
        else
            btn.append(create('span', 'atlas-card-result', D.rangeText(s, indicator().symbole, state.mode))); btn.addEventListener('click', () => selectCommune(c.id, true)); return btn; }));
        if (!sorted.length)
            list.append(create('p', 'atlas-small', 'Aucune commune pour cette sélection. Modifiez les filtres.'));
        if (focused) {
            const next = [...list.querySelectorAll('button')].find(x => x.dataset.id === focused);
            next?.focus({ preventScroll: true });
        }
    }
    function setCompare(enabled) { if (state.compare === enabled)
        return; if (enabled) {
        state.previousMode = state.mode;
        state.mode = 'value';
        state.horizon = proj();
    }
    else
        state.mode = state.previousMode; state.compare = enabled; map.setCompare(enabled); render(); setSplit(state.split); }
    function setSplit(n) { state.split = Math.max(0, Math.min(100, Number(n))); $('split').value = String(state.split); $('divider').style.left = state.split + '%'; $('divider-handle').setAttribute('aria-valuenow', String(state.split)); map.setSplit(state.split); }
    $('culture').addEventListener('change', e => load(e.target.value));
    $('indicator').addEventListener('change', e => { state.indicator = e.target.value; render(); });
    $('region').addEventListener('change', e => { state.region = e.target.value; render(); if (state.region)
        map.fit(displayed());
    else
        map.fit(); });
    $('commune').addEventListener('change', e => { if (e.target.value)
        selectCommune(e.target.value, true);
    else {
        state.selected = null;
        render();
    } });
    $('search').addEventListener('input', e => { state.search = e.target.value; render(); });
    $('search').addEventListener('keydown', e => { if (e.key === 'Enter') {
        e.preventDefault();
        const c = displayed()[0];
        if (c)
            selectCommune(c.id, true);
    } });
    $('status-filter').addEventListener('change', e => { state.status = e.target.value; render(); });
    $('sort').addEventListener('change', e => { state.sort = e.target.value; render(); });
    $('mode').addEventListener('click', e => { const button = e.target.closest('button[data-mode]'); if (!button || !state.payload)
        return; if (state.compare && button.dataset.mode !== 'value')
        setCompare(false); state.mode = button.dataset.mode; render(); });
    $('reset-filters').addEventListener('click', () => { if (!state.payload)
        return; if (state.compare)
        setCompare(false); Object.assign(state, { region: '', search: '', status: 'all', mode: 'delta', sort: 'name', horizon: proj(), indicator: state.payload.indicateurs.some(i => i.id === 'gdd') ? 'gdd' : state.payload.indicateurs[0].id }); $('search').value = ''; $('region').value = ''; $('status-filter').value = 'all'; $('sort').value = 'name'; $('indicator').value = state.indicator; render(); map.fit(); });
    $('refresh').addEventListener('click', () => load(state.payload?.culture || lastRequested, true));
    $('retry').addEventListener('click', () => load(lastRequested, true));
    $('compare').addEventListener('click', () => { if (state.payload)
        setCompare(!state.compare); });
    $('light').addEventListener('click', () => { if (!state.compare && root.dataset.maplibre === '1')
        map.setLight($('light').getAttribute('aria-pressed') !== 'true'); });
    $('split').addEventListener('input', e => setSplit(e.target.value));
    const handle = $('divider-handle');
    let dragging = null;
    handle.addEventListener('pointerdown', e => { e.preventDefault(); e.stopPropagation(); dragging = e.pointerId; handle.setPointerCapture?.(e.pointerId); });
    handle.addEventListener('pointermove', e => { if (dragging !== e.pointerId)
        return; const r = $('map-frame').getBoundingClientRect(); setSplit(Math.round(100 * (e.clientX - r.left) / r.width)); });
    for (const event of ['pointerup', 'pointercancel', 'lostpointercapture'])
        handle.addEventListener(event, () => dragging = null);
    handle.addEventListener('keydown', e => { if (['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(e.key)) {
        e.preventDefault();
        setSplit(e.key === 'Home' ? 0 : e.key === 'End' ? 100 : state.split + (e.key === 'ArrowLeft' ? -5 : 5));
    } });
    $('zoom-in').addEventListener('click', () => map.zoom(.5));
    $('zoom-out').addEventListener('click', () => map.zoom(-.5));
    $('fit').addEventListener('click', () => map.fit(state.region ? displayed() : null));
    function fullLabel(active) { $('full').setAttribute('aria-label', active ? 'Quitter le plein écran' : 'Agrandir la carte'); $('full').title = active ? 'Quitter le plein écran' : 'Agrandir la carte'; $('full').textContent = active ? '×' : '⛶'; }
    function leaveExpanded() { expanded = false; $('map-frame').classList.remove('atlas-expanded'); fullLabel(false); map.resize(); }
    $('full').addEventListener('click', async () => { if (document.fullscreenElement) {
        await document.exitFullscreen();
        return;
    } if (expanded) {
        leaveExpanded();
        return;
    } const frame = $('map-frame'); try {
        if (frame.requestFullscreen) {
            await frame.requestFullscreen();
            return;
        }
    }
    catch (_) { } expanded = true; frame.classList.add('atlas-expanded'); fullLabel(true); map.resize(); });
    document.addEventListener('fullscreenchange', () => { fullLabel(document.fullscreenElement === $('map-frame')); map.resize(); });
    document.addEventListener('keydown', e => { if (e.key === 'Escape' && expanded)
        leaveExpanded(); });
    for (const id of ['region-lines', 'department-lines'])
        $(id).addEventListener('change', () => map.setLines({ regions: $('region-lines').checked, departements: $('department-lines').checked }));
    updateLoading();
    map.init(JSON.parse(root.dataset.couches)).catch(() => { mapError = true; text('engine', 'Fond indisponible'); $('map-empty').hidden = false; text('map-empty', 'Fond géographique indisponible. Les territoires restent accessibles ci-dessous.'); }).finally(() => { loadingMap = false; updateLoading(); });
    load();
})();
