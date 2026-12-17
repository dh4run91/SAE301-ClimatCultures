/* Fonctions pures : valeurs, fourchettes et palettes. Aucun DOM, aucun réseau. */
(function (root, factory) {
    const api = factory();
    if (typeof module === 'object' && module.exports)
        module.exports = api;
    else
        root.ExplorerData = api;
})(typeof globalThis === 'object' ? globalThis : this, function () {
    'use strict';
    const fmt = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 2 });
    const valid = v => typeof v === 'number' && Number.isFinite(v);
    const val = (c, i, h, m) => c.series?.[i]?.[h]?.[m] || null;
    const reference = p => p.horizons.find(h => h.type === 'reference').id_horizon;
    const projection = p => p.horizons.find(h => h.type === 'projection').id_horizon;
    const statusColor = { partial: '#71664f', missing: '#748981' };
    const palettes = { value: ['#78c8cd', '#add795', '#e9d477', '#f1ae63'], delta: ['#55bbdd', '#c5d4cb', '#f2a45d'], spread: ['#88c7a6', '#a79bd7', '#e4a5d7'] };
    function entries(c, i, h, p) {
        return p.modeles.map(m => ({ id: m.id_modele, name: m.nom_complet || m.id_modele, record: val(c, i, h, m.id_modele) }));
    }
    function range(values) {
        if (!values.length)
            return null;
        const min = Math.min(...values), max = Math.max(...values);
        return { min, max, mean: (min + max) / 2, spread: max - min };
    }
    function summary(c, i, h, mode, p) {
        const r = reference(p), q = projection(p);
        const list = p.modeles.map(m => {
            const a = val(c, i, r, m.id_modele), b = val(c, i, q, m.id_modele), x = val(c, i, h, m.id_modele);
            const value = mode === 'delta' ? (valid(a?.valeur) && valid(b?.valeur) ? b.valeur - a.valeur : null) : (valid(x?.valeur) ? x.valeur : null);
            return { id: m.id_modele, name: m.nom_complet || m.id_modele, value, record: x, reference: a, projection: b };
        });
        const values = list.map(m => m.value).filter(valid), complete = values.length === p.modeles.length && p.modeles.length === 2;
        const fourchette = complete ? range(values) : null;
        return { status: complete ? 'complete' : values.length ? 'partial' : 'missing', count: values.length, models: list, range: fourchette,
            metric: fourchette ? (mode === 'spread' ? fourchette.spread : fourchette.mean) : null };
    }
    function bounds(points, i, h, mode, p) {
        // Échelle stable pour les deux horizons et tous les territoires, indépendamment du filtre régional.
        const values = mode === 'delta' ? points.map(c => summary(c, i, h, mode, p).metric).filter(valid) : points.flatMap(c => p.horizons.map(t => summary(c, i, t.id_horizon, mode, p).metric)).filter(valid);
        if (!values.length)
            return { min: 0, max: 0, has: false };
        if (mode === 'delta') {
            const a = Math.max(...values.map(Math.abs));
            return { min: -a, max: a, has: true };
        }
        if (mode === 'spread')
            return { min: 0, max: Math.max(...values), has: true };
        return { min: Math.min(...values), max: Math.max(...values), has: true };
    }
    function blend(a, b, t) { const A = a.slice(1).match(/../g).map(x => parseInt(x, 16)), B = b.slice(1).match(/../g).map(x => parseInt(x, 16)); return '#' + A.map((v, k) => Math.round(v + (B[k] - v) * t).toString(16).padStart(2, '0')).join(''); }
    function color(s, b, mode) {
        if (s.status !== 'complete' || !valid(s.metric))
            return statusColor[s.status] || statusColor.missing;
        const p = palettes[mode], t = b.max === b.min ? .5 : Math.max(0, Math.min(1, (s.metric - b.min) / (b.max - b.min))), k = t * (p.length - 1), j = Math.min(p.length - 2, Math.floor(k));
        return blend(p[j], p[j + 1], k - j);
    }
    function number(v, signed = false) { if (!valid(v))
        return '—'; const clean = Math.abs(v) < .005 ? 0 : v; return (signed && clean > 0 ? '+' : '') + fmt.format(clean); }
    function rangeText(s, unit, mode) {
        if (s.status === 'partial')
            return 'Partiel · ' + s.count + '/2';
        if (!s.range)
            return 'Non calculable';
        if (mode === 'spread')
            return number(s.range.spread) + ' ' + unit;
        const signed = mode === 'delta', a = number(s.range.min, signed), b = number(s.range.max, signed);
        return (a === b ? a : a + ' à ' + b) + ' ' + unit;
    }
    function normalize(t) { return String(t ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase().trim(); }
    function matches(c, search) { const n = normalize(search); return !n || normalize([c.nom, c.id, c.region, c.departement].join(' ')).includes(n); }
    return { valid, val, reference, projection, entries, summary, bounds, color, number, rangeText, normalize, matches, palettes, statusColor };
});
