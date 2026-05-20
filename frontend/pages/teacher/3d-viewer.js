/**
 * teacher/3d-viewer.js
 * Teacher 3D Preview — uses the shared ModelViewer3D ES-module class.
 *
 * Pages that include this script MUST have:
 *   1. An importmap block for Three.js r160 (see below) BEFORE this script tag.
 *   2. The api.js helper already loaded.
 *   3. The HTML structure for the 3D viewer panel (see dashboard.html).
 *
 * Public API (called from dashboard.html buttons / cards):
 *   load3DModel(modelId, name, description)
 *   close3DViewer()
 *
 * Required importmap (add to <head> of dashboard.html):
 * <script type="importmap">
 * { "imports": {
 *     "three":          "https://cdn.jsdelivr.net/npm/three@0.160.0/build/three.module.js",
 *     "three/addons/":  "https://cdn.jsdelivr.net/npm/three@0.160.0/examples/jsm/"
 * }}
 * </script>
 */

import { ModelViewer3D } from '../../js/viewer3d.js';

/* ─── Module state ─────────────────────────────────── */
let _viewer = null;   // ModelViewer3D instance
let _activeId = null;   // currently-loaded model id

/* ── Helpers: read required DOM elements ─────────────── */
const el = (id) => document.getElementById(id);

/* ─── Public: open viewer and load a model ─────────────
 * @param {string} modelId  — MongoDB _id (for /api/3d/file/<id>)
 *                            OR project id  (for /api/3d/project-models/file/<id>)
 * @param {string} name     — Display name
 * @param {string} desc     — Description text
 * @param {boolean} isProject — true = serve from 3_models/ folder; false = DB upload
 */
async function load3DModel(modelId, name, desc, isProject = true) {
    /* Update labels */
    const titleEl = el('p3d-title');
    const infoEl = el('p3d-info');
    const loadEl = el('p3d-loading');
    if (titleEl) titleEl.textContent = '🌐  ' + name;
    if (infoEl) infoEl.innerHTML = `<h3>${name}</h3><div class="info-desc">${desc || 'No description available for this model.'}</div>`;
    if (loadEl) { loadEl.style.display = 'flex'; el('p3d-load-txt').textContent = 'Preparing ' + name + '…'; }

    /* Reset voice panel whenever a new model loads */
    if (typeof window._p3dVoiceStop === 'function') window._p3dVoiceStop();
    const voicePanel = el('p3d-voice-panel');
    if (voicePanel) voicePanel.classList.remove('active');
    const voiceBtn = el('p3d-btn-voice');
    if (voiceBtn) { voiceBtn.classList.remove('active'); voiceBtn.textContent = '🔊 Voice'; }

    /* Store model name and set voice sentences (prefer detailed hardcoded explanations, fallback to description) */
    window._p3dCurrentModelName = name || '';
    window._p3dVoiceSentIdx = 0;
    const explanationMatch = typeof window._p3dLookupExplanation === 'function' ? window._p3dLookupExplanation(name) : null;
    if (explanationMatch && explanationMatch.length > 0) {
        window._p3dVoiceSentences = explanationMatch;
    } else if (desc && desc.trim()) {
        window._p3dVoiceSentences = desc.match(/[^.!?]+[.!?]+/g) || [desc];
    } else {
        window._p3dVoiceSentences = [`This is a 3D model of ${name || 'an educational topic'}.`];
    }

    /* If same model already loaded — nothing to do */
    if (_activeId === modelId && _viewer) {
        if (loadEl) loadEl.style.display = 'none';
        return;
    }

    /* Dispose previous viewer */
    if (_viewer) { _viewer.dispose(); _viewer = null; }
    _activeId = modelId;

    /* Find/create the canvas wrapper */
    const wrap = el('p3d-canvas-wrap');
    if (!wrap) {
        console.error('[3d-viewer] Missing #p3d-canvas-wrap element');
        return;
    }

    /* Initialise viewer */
    _viewer = new ModelViewer3D(wrap, {
        autoRotate: false,
        bgColor: 0x050510,
        onProgress(pct) {
            const bar = el('p3d-progress-fill');
            const pctEl = el('p3d-progress-pct');
            if (bar) bar.style.width = pct + '%';
            if (pctEl) pctEl.textContent = pct + '%';
            if (loadEl && pct < 100) loadEl.style.display = 'flex';
        },
        onLoad() {
            if (loadEl) loadEl.style.display = 'none';
            _bindToolbar();
        },
        onError(err) {
            if (loadEl) {
                loadEl.style.display = 'flex';
                loadEl.textContent = '⚠️ Failed: ' + (err.message || 'unknown error');
            }
            console.error('[3d-viewer]', err);
        }
    });

    /* Build model URL */
    const url = isProject
        ? `/api/3d/project-models/file/${modelId}`
        : `/api/3d/file/${modelId}`;

    const token = typeof getToken === 'function' ? getToken() : null;
    await _viewer.loadModel(url, token);

    // Solar System uses faster zoom step for easier navigation
    if (name && name.toLowerCase().includes('solar')) {
        _viewer.setZoomStep(0.22);  // 22% per tick
    } else {
        _viewer.resetZoomStep();    // 8% default
    }
}

/* ─── Internal: bind toolbar buttons ────────────────── */
function _bindToolbar() {
    const btnWire = el('p3d-btn-wireframe');
    const btnAxes = el('p3d-btn-axes');
    const btnLabels = el('p3d-btn-labels');
    const btnSpin = el('p3d-btn-spin');
    const btnTour = el('p3d-btn-tour');
    const btnVoice = el('p3d-btn-voice');
    const btnReset = el('p3d-btn-reset');
    const btnFullscr = el('p3d-btn-fullscreen');

    /* Enable all buttons */
    [btnWire, btnAxes, btnLabels, btnSpin, btnTour, btnVoice, btnReset, btnFullscr]
        .forEach(b => { if (b) b.disabled = false; });

    if (btnWire) {
        btnWire.onclick = () => {
            const on = _viewer?.toggleWireframe();
            btnWire.classList.toggle('active', on);
        };
    }
    if (btnAxes) {
        btnAxes.onclick = () => {
            const on = _viewer?.toggleAxes();
            btnAxes.classList.toggle('active', on);
        };
    }
    if (btnLabels) {
        btnLabels.onclick = () => {
            const on = _viewer?.toggleLabels();
            btnLabels.classList.toggle('active', on);
        };
    }
    if (btnSpin) {
        let spinning = false;
        btnSpin.onclick = () => {
            spinning = !spinning;
            _viewer?.setAutoRotate(spinning);
            btnSpin.classList.toggle('active', spinning);
            btnSpin.textContent = spinning ? '⏸ Stop' : '🔄 Spin';
        };
    }
    if (btnTour) {
        btnTour.onclick = () => {
            _viewer?.startGuidedTour();
            btnTour.classList.add('active');
            setTimeout(() => btnTour.classList.remove('active'), 12000);
        };
    }
    if (btnVoice) {
        btnVoice.onclick = () => {
            const voicePanel = el('p3d-voice-panel');
            if (!voicePanel) return;
            
            // If already playing, stop it
            if (voicePanel.classList.contains('active') && window._p3dVoiceActive) {
                if (typeof window._p3dVoiceStop === 'function') window._p3dVoiceStop();
                voicePanel.classList.remove('active');
                btnVoice.classList.remove('active');
                return;
            }

            window._p3dVoiceSentIdx = 0;
            voicePanel.classList.add('active');
            btnVoice.classList.add('active');
            if (typeof window._p3dVoicePlay === 'function') {
                setTimeout(() => window._p3dVoicePlay(), 100);
            }
        };
    }
    if (btnReset) {
        btnReset.onclick = () => _viewer?.resetView();
    }
    if (btnFullscr) {
        btnFullscr.onclick = () => _viewer?.toggleFullscreen();
    }
}

function _resetToolbarState() {
    ['p3d-btn-wireframe', 'p3d-btn-axes', 'p3d-btn-labels',
        'p3d-btn-spin', 'p3d-btn-tour', 'p3d-btn-voice'].forEach(id => {
            el(id)?.classList.remove('active');
        });
    const spin = el('p3d-btn-spin');
    if (spin) spin.textContent = '🔄 Spin';
    const voice = el('p3d-btn-voice');
    if (voice) voice.textContent = '🔊 Voice';
    const labels = el('p3d-btn-labels');
    if (labels) labels.textContent = '🏷️ Labels';
    const tour = el('p3d-btn-tour');
    if (tour) tour.textContent = '🎯 Tour';
    /* Re-disable all buttons until next model loads */
    ['p3d-btn-wireframe', 'p3d-btn-axes', 'p3d-btn-labels',
        'p3d-btn-spin', 'p3d-btn-tour', 'p3d-btn-voice',
        'p3d-btn-reset', 'p3d-btn-fullscreen'].forEach(id => {
            const b = el(id); if (b) b.disabled = true;
        });
}

/* ─── Public: close viewer ────────────────────────── */
function close3DViewer() {
    if (_viewer) {
        _viewer.dispose();
        _viewer = null;
    }
    _activeId = null;
    _resetToolbarState();
    if (typeof window._p3dVoiceStop === 'function') window._p3dVoiceStop();
    const voicePanel = el('p3d-voice-panel');
    if (voicePanel) voicePanel.classList.remove('active');
}

/* ─── Expose as globals for onclick= in dashboard.html ─ */
window.load3DModel = load3DModel;
window.close3DViewer = close3DViewer;

