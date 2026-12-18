/* Deux moteurs, mêmes données géographiques et mêmes couleurs.
 * MapLibre : un seul contexte WebGL, fond vectoriel local.
 * SVG : sans GPU, et comparaison synchronisée sans créer deux contextes WebGL.
 */
(function (root) {
    'use strict';
    const NS = 'http://www.w3.org/2000/svg', W = 4096, BASE = 512;
    const NATIONAL = [[-5.7, 41.1], [9.8, 51.5]];
    const EMPTY = { type: 'FeatureCollection', features: [] };
    const clamp = (n, a, b) => Math.max(a, Math.min(b, n));
    const merc = ([lon, lat]) => [(lon + 180) / 360, (1 - Math.log(Math.tan(Math.PI / 4 + clamp(lat, -85, 85) * Math.PI / 360)) / Math.PI) / 2];
    const unmerc = ([x, y]) => [x * 360 - 180, Math.atan(Math.sinh(Math.PI * (1 - 2 * y))) * 180 / Math.PI];
    const copyCamera = c => ({ center: [...c.center], zoom: c.zoom });
    const fitCamera = (b, w, h, pad = 54) => {
        const a = merc(b[0]), z = merc(b[1]);
        const dx = Math.max(.001, Math.abs(z[0] - a[0])), dy = Math.max(.001, Math.abs(z[1] - a[1]));
        const s = Math.min(Math.max(80, w - 2 * pad) / dx, Math.max(80, h - 2 * pad) / dy);
        return { center: unmerc([(a[0] + z[0]) / 2, (a[1] + z[1]) / 2]), zoom: clamp(Math.log2(s / BASE), 3, 8) };
    };
    const make = (tag, attrs = {}, text = null) => { const e = document.createElementNS(NS, tag); for (const [k, v] of Object.entries(attrs))
        e.setAttribute(k, String(v)); if (text !== null)
        e.textContent = text; return e; };
    const pathGeometry = g => {
        if (!g || !['Polygon', 'MultiPolygon'].includes(g.type))
            return '';
        const polys = g.type === 'Polygon' ? [g.coordinates] : g.coordinates;
        return polys.map(p => p.map(r => r.map((v, i) => { const [x, y] = merc(v); return `${i ? 'L' : 'M'}${(x * W).toFixed(4)} ${(y * W).toFixed(4)}`; }).join('') + 'Z').join('')).join('');
    };
    const featureCollection = points => ({ type: 'FeatureCollection', features: points.filter(p => p.coord).map(p => ({ type: 'Feature', id: p.id, geometry: { type: 'Point', coordinates: p.coord }, properties: { id: p.id, nom: p.nom, color: p.color, status: p.status, selected: p.selected } })) });
    function visibleLabel(p, x, y, boxes, width, height) {
        const w = Math.min(145, p.nom.length * 6.4 + 5), h = 14;
        const options = [[12, -10, 'start'], [12, 18, 'start'], [-12, -10, 'end'], [-12, 18, 'end']];
        for (const [dx, dy, anchor] of options) {
            const left = x + dx - (anchor === 'end' ? w : 0), top = y + dy - h + 3, b = { l: left, t: top, r: left + w, b: top + h };
            if (b.l < 3 || b.r > width - 3 || b.t < 3 || b.b > height - 3)
                continue;
            if (boxes.some(a => b.l < a.r && b.r > a.l && b.t < a.b && b.b > a.t))
                continue;
            boxes.push(b);
            return { dx, dy, anchor };
        }
        return null;
    }
    async function getGeo(url) { const r = await fetch(url, { credentials: 'same-origin' }); if (!r.ok)
        throw Error('Fond indisponible'); const data = await r.json(); if (data?.type !== 'FeatureCollection' || !Array.isArray(data.features))
        throw Error('Fond invalide'); return data; }
    class SvgRenderer {
        constructor(container, geo, options) {
            this.container = container;
            this.geo = geo;
            this.options = options;
            this.camera = copyCamera(options.camera);
            this.points = [];
            this.lines = { regions: true, departements: true };
            this.raf = 0;
            this.destroyed = false;
            this.svg = make('svg', { 'aria-hidden': options.interactive ? 'false' : 'true' });
            container.append(this.svg);
            this.geoGroup = make('g');
            this.geoGroup.append(this.graticule());
            this.geoGroup.append(this.paths(geo.regions ? { ...geo.fond, features: geo.fond.features.filter(f => !f.properties.france) } : geo.fond, 'atlas-land', true));
            if (geo.regions)
                this.geoGroup.append(this.paths(geo.regions, 'atlas-land france atlas-detailed-land'));
            this.regionGroup = this.paths(geo.regions, 'atlas-region-path');
            this.depGroup = this.paths(geo.departements, 'atlas-department-path');
            this.geoGroup.append(this.regionGroup, this.depGroup);
            this.svg.append(this.geoGroup);
            this.countryGroup = make('g');
            this.markerGroup = make('g');
            this.svg.append(this.countryGroup, this.markerGroup);
            this.countryLabels = [];
            for (const f of geo.fond.features) {
                if (f.properties.france || !f.properties.label)
                    continue;
                const label = make('text', { class: 'atlas-svg-country' }, f.properties.nom.toUpperCase());
                this.countryGroup.append(label);
                this.countryLabels.push([f.properties.label, label]);
            }
            this.markers = new Map();
            if (options.interactive)
                this.bind();
            this.resize();
        }
        paths(collection, klass, land = false) { const group = make('g'); for (const f of collection?.features || []) {
            const d = pathGeometry(f.geometry);
            if (!d)
                continue;
            group.append(make('path', { d, class: klass + (land && f.properties?.france ? ' france' : ''), 'fill-rule': 'evenodd' }));
        } return group; }
        graticule() { const g = make('g'); for (let lon = -16; lon <= 24; lon += 2) {
            const [x, y1] = merc([lon, 34]), [, y2] = merc([lon, 60]);
            g.append(make('path', { class: 'atlas-graticule', d: `M${x * W} ${y1 * W}L${x * W} ${y2 * W}` }));
        } for (let lat = 34; lat <= 60; lat += 2) {
            const [x1, y] = merc([-16, lat]), [x2] = merc([24, lat]);
            g.append(make('path', { class: 'atlas-graticule', d: `M${x1 * W} ${y * W}L${x2 * W} ${y * W}` }));
        } return g; }
        resize() { const r = this.container.getBoundingClientRect(); this.width = Math.max(1, r.width); this.height = Math.max(1, r.height); this.svg.setAttribute('viewBox', `0 0 ${this.width} ${this.height}`); this.render(); }
        getCamera() { return copyCamera(this.camera); }
        setCamera(c, notify = false) { this.camera = { center: [clamp(c.center[0], -16, 23), clamp(c.center[1], 34, 60)], zoom: clamp(c.zoom, 3, 8) }; this.schedule(); if (notify)
            this.options.onMove?.(this.getCamera()); }
        scale() { return BASE * 2 ** this.camera.zoom; }
        project(coord) { const [x, y] = merc(coord), [cx, cy] = merc(this.camera.center), s = this.scale(); return [this.width / 2 + (x - cx) * s, this.height / 2 + (y - cy) * s]; }
        pan(dx, dy) { const [x, y] = merc(this.camera.center), s = this.scale(); this.setCamera({ center: unmerc([x - dx / s, y - dy / s]), zoom: this.camera.zoom }, true); }
        zoom(amount, anchor = [this.width / 2, this.height / 2]) { const old = this.scale(), next = clamp(this.camera.zoom + amount, 3, 8), s = BASE * 2 ** next; const [x, y] = merc(this.camera.center), dx = anchor[0] - this.width / 2, dy = anchor[1] - this.height / 2; this.setCamera({ center: unmerc([x + dx / old - dx / s, y + dy / old - dy / s]), zoom: next }, true); }
        schedule() { if (!this.raf && !this.destroyed)
            this.raf = requestAnimationFrame(() => { this.raf = 0; this.render(); }); }
        setLines(lines) { this.lines = lines; this.schedule(); }
        setPoints(points) {
            this.points = points.filter(p => p.coord);
            const ids = new Set(this.points.map(p => p.id));
            for (const [id, m] of this.markers) {
                if (!ids.has(id)) {
                    m.g.remove();
                    this.markers.delete(id);
                }
            }
            for (const p of this.points) {
                let m = this.markers.get(p.id);
                if (!m) {
                    const g = make('g', { class: 'atlas-svg-marker', 'data-id': p.id });
                    if (this.options.interactive) {
                        g.setAttribute('role', 'button');
                        g.setAttribute('tabindex', '0');
                        g.addEventListener('click', () => this.options.onSelect(p.id));
                        g.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') {
                            e.preventDefault();
                            e.stopPropagation();
                            this.options.onSelect(p.id);
                        } });
                    }
                    const halo = make('circle', { r: 14, class: 'halo' }), circle = make('circle', { r: 7.3 }), outline = make('circle', { r: 7.8, class: 'marker-outline' }), label = make('text', { class: 'city-label' }), title = make('title');
                    g.append(halo, circle, outline, label, title);
                    this.markerGroup.append(g);
                    m = { g, halo, circle, outline, label, title };
                    this.markers.set(p.id, m);
                }
                m.g.classList.toggle('selected', p.selected);
                m.halo.setAttribute('fill', p.color);
                m.halo.setAttribute('r', p.selected ? '18' : '13');
                m.circle.setAttribute('fill', p.color);
                m.outline.setAttribute('stroke-dasharray', p.status === 'partial' ? '2 2' : 'none');
                m.outline.setAttribute('stroke', p.status === 'partial' ? '#ffdd9b' : '#f3f6e8');
                m.outline.setAttribute('r', p.selected ? '10' : '7.8');
                m.label.textContent = p.nom;
                m.title.textContent = `${p.nom} · ${p.text}`;
                if (this.options.interactive) {
                    m.g.setAttribute('aria-label', `${p.nom} : ${p.text}`);
                    m.g.setAttribute('aria-pressed', String(p.selected));
                }
            }
            this.schedule();
        }
        render() {
            if (this.destroyed || !this.width || !this.height)
                return;
            const [cx, cy] = merc(this.camera.center), s = this.scale();
            this.geoGroup.setAttribute('transform', `translate(${this.width / 2 - cx * s} ${this.height / 2 - cy * s}) scale(${s / W})`);
            this.regionGroup.style.display = this.lines.regions ? '' : 'none';
            this.depGroup.style.display = this.lines.departements && this.camera.zoom >= 5.6 ? '' : 'none';
            for (const [coord, label] of this.countryLabels) {
                const [x, y] = this.project(coord);
                label.setAttribute('x', x);
                label.setAttribute('y', y);
                label.style.display = this.camera.zoom < 6.4 ? '' : 'none';
            }
            const points = [...this.points].sort((a, b) => Number(b.selected) - Number(a.selected) || a.nom.localeCompare(b.nom, 'fr'));
            const positions = points.map(p => ({ p, xy: this.project(p.coord) }));
            const boxes = positions.map(({ xy: [x, y] }) => ({ l: x - 9, r: x + 9, t: y - 9, b: y + 9 }));
            for (const { p, xy: [x, y] } of positions) {
                const m = this.markers.get(p.id);
                m.g.setAttribute('transform', `translate(${x} ${y})`);
                const label = visibleLabel(p, x, y, boxes, this.width, this.height);
                m.label.style.display = label ? '' : 'none';
                if (label) {
                    m.label.setAttribute('x', label.dx);
                    m.label.setAttribute('y', label.dy);
                    m.label.setAttribute('text-anchor', label.anchor);
                }
                if (p.selected)
                    this.markerGroup.append(m.g);
            }
        }
        bind() {
            let drag = null;
            const svg = this.svg;
            svg.addEventListener('pointerdown', e => { if (e.button !== 0 || e.target.closest?.('.atlas-svg-marker'))
                return; drag = { id: e.pointerId, x: e.clientX, y: e.clientY }; svg.setPointerCapture?.(e.pointerId); });
            svg.addEventListener('pointermove', e => { if (!drag || drag.id !== e.pointerId)
                return; this.pan(e.clientX - drag.x, e.clientY - drag.y); drag.x = e.clientX; drag.y = e.clientY; });
            for (const name of ['pointerup', 'pointercancel', 'lostpointercapture'])
                svg.addEventListener(name, () => { drag = null; });
            svg.addEventListener('wheel', e => { e.preventDefault(); const r = svg.getBoundingClientRect(); this.zoom(e.deltaY < 0 ? .3 : -.3, [e.clientX - r.left, e.clientY - r.top]); }, { passive: false });
        }
        destroy() { this.destroyed = true; if (this.raf)
            cancelAnimationFrame(this.raf); this.container.remove(); }
    }
    function mapStyle(geo) {
        const sources = { fond: { type: 'geojson', data: geo.regions ? { ...geo.fond, features: geo.fond.features.filter(f => !f.properties.france) } : geo.fond }, points: { type: 'geojson', data: EMPTY }, regions: { type: 'geojson', data: geo.regions || EMPTY }, departements: { type: 'geojson', data: geo.departements || EMPTY } };
        return { version: 8, sources, layers: [
                { id: 'water', type: 'background', paint: { 'background-color': '#101d20' } },
                { id: 'land', type: 'fill', source: 'fond', paint: { 'fill-color': ['case', ['==', ['get', 'france'], true], '#30463a', '#25352f'] } },
                { id: 'boundaries', type: 'line', source: 'fond', paint: { 'line-color': ['case', ['==', ['get', 'france'], true], '#a1b29a', '#536459'], 'line-width': ['case', ['==', ['get', 'france'], true], 1.3, 1] } },
                { id: 'france-detail', type: 'fill', source: 'regions', paint: { 'fill-color': '#30463a', 'fill-outline-color': '#30463a' } },
                { id: 'regions', type: 'line', source: 'regions', paint: { 'line-color': '#788d74', 'line-width': .8, 'line-opacity': .8 } },
                { id: 'departements', type: 'line', source: 'departements', minzoom: 5.6, paint: { 'line-color': '#738772', 'line-width': .6, 'line-opacity': .55 } },
                { id: 'point-halo', type: 'circle', source: 'points', paint: { 'circle-radius': ['case', ['==', ['get', 'selected'], true], 18, 13], 'circle-color': ['get', 'color'], 'circle-opacity': .18 } },
                { id: 'point', type: 'circle', source: 'points', paint: { 'circle-radius': ['case', ['==', ['get', 'selected'], true], 9, 7.3], 'circle-color': ['get', 'color'], 'circle-stroke-color': ['case', ['==', ['get', 'selected'], true], '#d4e95e', ['==', ['get', 'status'], 'partial'], '#ffdd9b', '#e8f0df'], 'circle-stroke-width': ['case', ['==', ['get', 'selected'], true], 2.5, ['==', ['get', 'status'], 'partial'], 2, 1.3] } }
            ] };
    }
    class GlRenderer {
        constructor(container, geo, options) {
            this.container = container;
            this.geo = geo;
            this.options = options;
            this.labels = new Map();
            this.points = [];
            this.countries = [];
            this.ready = false;
            this.destroyed = false;
            this.lines = { regions: true, departements: true };
            this.map = new root.maplibregl.Map({ container, style: mapStyle(geo), center: options.camera.center, zoom: options.camera.zoom, minZoom: 3, maxZoom: 8, maxBounds: [[-16, 34], [23, 60]], renderWorldCopies: false, dragRotate: false, pitchWithRotate: false, touchPitch: false, attributionControl: false, keyboard: false, pixelRatio: Math.min(root.devicePixelRatio || 1, 1.5), canvasContextAttributes: { antialias: false, powerPreference: 'low-power', failIfMajorPerformanceCaveat: true }, fadeDuration: 0 });
            this.map.touchZoomRotate?.disableRotation();
        }
        async init() {
            await new Promise((resolve, reject) => { let settled = false; const finish = (error) => { if (settled)
                return; settled = true; clearTimeout(timer); this.map.off('load', onLoad); this.map.off('error', onError); error ? reject(error) : resolve(); }; const onLoad = () => finish(); const onError = () => finish(Error('MapLibre indisponible')); const timer = setTimeout(() => finish(Error('Délai WebGL')), 7000); this.map.on('load', onLoad); this.map.on('error', onError); if (this.map.loaded())
                finish(); });
            if (this.destroyed)
                return;
            this.ready = true;
            this.map.addControl(new root.maplibregl.ScaleControl({ maxWidth: 85, unit: 'metric' }), 'bottom-left');
            this.map.on('click', 'point', e => { const id = e.features?.[0]?.properties?.id; if (id)
                this.options.onSelect(id); });
            this.map.on('mouseenter', 'point', () => this.map.getCanvas().style.cursor = 'pointer');
            this.map.on('mouseleave', 'point', () => this.map.getCanvas().style.cursor = '');
            this.map.on('move', () => { this.positionLabels(); this.options.onMove?.(this.getCamera()); });
            this.map.getCanvas().addEventListener('webglcontextlost', () => { if (!this.destroyed)
                this.options.onFailure?.(); });
            for (const f of this.geo.fond.features) {
                if (f.properties.france || !f.properties.label)
                    continue;
                const e = document.createElement('span');
                e.className = 'atlas-gl-country';
                e.textContent = f.properties.nom;
                const marker = new root.maplibregl.Marker({ element: e }).setLngLat(f.properties.label).addTo(this.map);
                this.countries.push({ marker, e });
            }
            this.setLines(this.lines);
            this.setPoints(this.points);
        }
        resize() { if (!this.destroyed)
            this.map.resize(); }
        getCamera() { const c = this.map.getCenter(); return { center: [c.lng, c.lat], zoom: this.map.getZoom() }; }
        setCamera(c) { if (!this.destroyed)
            this.map.jumpTo({ center: c.center, zoom: c.zoom }); }
        pan(dx, dy) { this.map.panBy([-dx, -dy], { duration: 0 }); }
        zoom(amount) { this.map.zoomTo(clamp(this.map.getZoom() + amount, 3, 8), { duration: root.matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 160 }); }
        setLines(lines) { this.lines = lines; if (this.ready) {
            for (const k of ['regions', 'departements'])
                this.map.setLayoutProperty(k, 'visibility', lines[k] ? 'visible' : 'none');
        } }
        setPoints(points) {
            this.points = points.filter(p => p.coord);
            if (!this.ready || this.destroyed)
                return;
            this.map.getSource('points').setData(featureCollection(this.points));
            const ids = new Set(this.points.map(p => p.id));
            for (const [id, m] of this.labels) {
                if (!ids.has(id)) {
                    m.marker.remove();
                    this.labels.delete(id);
                }
            }
            for (const p of this.points) {
                let m = this.labels.get(p.id);
                if (!m) {
                    const e = document.createElement('button');
                    e.type = 'button';
                    e.className = 'atlas-gl-label';
                    e.addEventListener('click', ev => { ev.stopPropagation(); this.options.onSelect(p.id); });
                    const marker = new root.maplibregl.Marker({ element: e, anchor: 'left', offset: [10, -9] }).setLngLat(p.coord).addTo(this.map);
                    m = { e, marker };
                    this.labels.set(p.id, m);
                }
                m.e.textContent = p.nom;
                m.e.title = p.text;
                m.e.setAttribute('aria-label', `${p.nom} : ${p.text}`);
                m.e.setAttribute('aria-pressed', String(p.selected));
                m.e.classList.toggle('selected', p.selected);
                m.marker.setLngLat(p.coord);
            }
            this.positionLabels();
        }
        positionLabels() {
            if (!this.ready || this.destroyed)
                return;
            const r = this.container.getBoundingClientRect(), width = r.width, height = r.height;
            const positions = [...this.points].sort((a, b) => Number(b.selected) - Number(a.selected) || a.nom.localeCompare(b.nom, 'fr')).map(p => ({ p, xy: this.map.project(p.coord) }));
            const boxes = positions.map(({ xy: { x, y } }) => ({ l: x - 9, r: x + 9, t: y - 9, b: y + 9 }));
            for (const { p, xy: { x, y } } of positions) {
                const m = this.labels.get(p.id);
                if (!m)
                    continue;
                const label = visibleLabel(p, x, y, boxes, width, height);
                m.e.hidden = !label;
                if (label) {
                    const w = Math.min(145, p.nom.length * 6.4 + 5);
                    m.marker.setOffset([label.anchor === 'end' ? label.dx - w : label.dx, label.dy - 5]);
                }
            }
            for (const m of this.countries)
                m.e.hidden = this.map.getZoom() >= 6.4;
        }
        destroy() { if (this.destroyed)
            return; this.destroyed = true; this.map.remove(); this.container.remove(); }
    }
    class AtlasMap {
        constructor(primary, secondary, options) {
            this.primaryEl = primary;
            this.secondaryEl = secondary;
            this.options = options;
            this.primary = null;
            this.secondary = null;
            this.geo = null;
            this.pending = null;
            this.points = [];
            this.rightPoints = [];
            this.compare = false;
            this.generation = 0;
            this.preferLight = options.light || false;
            this.glFailed = false;
            this.lines = { regions: true, departements: true };
            this.camera = fitCamera(NATIONAL, primary.clientWidth || 600, primary.clientHeight || 450);
            this.ready = false;
            primary.addEventListener('keydown', e => { if (e.target !== primary && e.target.tagName?.toLowerCase() === 'button')
                return; if (['+', '=', '-', 'ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) {
                e.preventDefault();
                if (e.key === '+' || e.key === '=')
                    this.zoom(.5);
                else if (e.key === '-')
                    this.zoom(-.5);
                else
                    this.primary?.pan(e.key === 'ArrowLeft' ? 60 : e.key === 'ArrowRight' ? -60 : 0, e.key === 'ArrowUp' ? 60 : e.key === 'ArrowDown' ? -60 : 0);
            } });
            if (root.ResizeObserver) {
                this.observer = new ResizeObserver(() => this.resize());
                this.observer.observe(primary);
            }
            else
                root.addEventListener('resize', () => this.resize());
        }
        async init(urls) {
            const fond = await getGeo(urls.fond);
            this.geo = { fond };
            await Promise.all(['regions', 'departements'].map(async (k) => { if (urls[k]) {
                try {
                    this.geo[k] = await getGeo(urls[k]);
                }
                catch (_) {
                    this.options.onNotice?.('Un contour administratif n’a pas pu être chargé.');
                }
            } }));
            this.camera = fitCamera(NATIONAL, this.primaryEl.clientWidth || 600, this.primaryEl.clientHeight || 450);
            this.ready = true;
            this.options.onLayers?.({ regions: !!this.geo.regions, departements: !!this.geo.departements });
            this.rebuild();
        }
        mount(parent) { const div = document.createElement('div'); div.className = 'atlas-render'; parent.append(div); return div; }
        moved(c) { this.camera = copyCamera(c); this.secondary?.setCamera(c); }
        createSvg(parent, interactive) { const r = new SvgRenderer(this.mount(parent), this.geo, { camera: this.camera, interactive, onSelect: this.options.onSelect, onMove: interactive ? c => this.moved(c) : null }); r.setLines(this.lines); return r; }
        async rebuild() {
            if (!this.ready)
                return;
            const ticket = ++this.generation;
            if (this.pending) {
                this.pending.destroy();
                this.pending = null;
            }
            if (this.primary) {
                this.camera = this.primary.getCamera();
                this.primary.destroy();
            }
            this.secondary?.destroy();
            this.secondary = null;
            this.primary = this.createSvg(this.primaryEl, true);
            this.primary.setPoints(this.points);
            this.secondaryEl.hidden = !this.compare;
            if (this.compare) {
                this.secondary = this.createSvg(this.secondaryEl, false);
                this.secondary.setPoints(this.rightPoints);
                this.options.onEngine?.('Comparaison · SVG', true);
                return;
            }
            if (this.preferLight || this.glFailed || !root.maplibregl || !this.options.gl) {
                this.options.onEngine?.(this.glFailed ? 'Mode léger · WebGL indisponible' : !this.options.gl ? 'Mode léger · SVG local' : 'Mode léger · SVG', true);
                return;
            }
            this.options.onEngine?.('Initialisation WebGL…', false);
            let gl = null;
            const node = this.mount(this.primaryEl);
            node.style.visibility = 'hidden';
            try {
                gl = new GlRenderer(node, this.geo, { camera: this.camera, onSelect: this.options.onSelect, onMove: c => { if (this.primary === gl)
                        this.moved(c); }, onFailure: () => { if (this.primary === gl) {
                        this.glFailed = true;
                        this.rebuild();
                    } } });
                this.pending = gl;
                await gl.init();
                if (ticket !== this.generation || gl.destroyed) {
                    gl.destroy();
                    return;
                }
                this.pending = null;
                this.camera = this.primary.getCamera();
                gl.setCamera(this.camera);
                gl.setLines(this.lines);
                gl.setPoints(this.points);
                this.primary.destroy();
                this.primary = gl;
                node.style.visibility = '';
                gl.resize();
                this.options.onEngine?.('MapLibre · WebGL', false);
            }
            catch (_) {
                if (gl)
                    gl.destroy();
                else
                    node.remove();
                if (ticket !== this.generation)
                    return;
                this.pending = null;
                this.glFailed = true;
                this.options.onEngine?.('Mode léger · WebGL indisponible', true);
            }
        }
        setCompare(enabled) { if (this.compare === enabled)
            return; this.compare = enabled; this.rebuild(); }
        setLight(enabled) { this.preferLight = enabled; if (!enabled)
            this.glFailed = false; this.rebuild(); }
        setPoints(left, right = []) { this.points = left; this.rightPoints = right; this.primary?.setPoints(left); this.secondary?.setPoints(right); }
        setLines(lines) { this.lines = lines; this.primary?.setLines(lines); this.secondary?.setLines(lines); }
        setSplit(n) { this.secondaryEl.style.clipPath = `inset(0 0 0 ${clamp(n, 0, 100)}%)`; }
        resize() { this.primary?.resize(); this.secondary?.resize(); this.pending?.resize(); }
        zoom(amount) { this.primary?.zoom(amount); }
        fit(points = null) { const coords = (points || []).map(p => p.coord || p.coordonnees).filter(Boolean); let b = NATIONAL; if (points && coords.length) {
            b = [[Math.min(...coords.map(x => x[0])) - .3, Math.min(...coords.map(x => x[1])) - .3], [Math.max(...coords.map(x => x[0])) + .3, Math.max(...coords.map(x => x[1])) + .3]];
        } const c = fitCamera(b, this.primaryEl.clientWidth || 600, this.primaryEl.clientHeight || 450); this.camera = c; this.primary?.setCamera(c, true); this.secondary?.setCamera(c); }
        focus(coord) { if (!coord)
            return; const c = { center: coord, zoom: Math.max(this.camera.zoom, 5.6) }; this.camera = c; this.primary?.setCamera(c, true); this.secondary?.setCamera(c); }
    }
    root.ExplorerMap = { AtlasMap, fitCamera, merc, unmerc };
})(window);
