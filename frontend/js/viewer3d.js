/**
 * viewer3d.js — Shared Three.js r160 ES-module 3D model viewer
 * Used by: student/models.html, teacher/dashboard.html, admin/models.html
 * 
 * Usage (in a page that has an importmap for three):
 *   import { ModelViewer3D } from '../../js/viewer3d.js';
 *   const viewer = new ModelViewer3D(containerElement, { onProgress, onError, onLoad });
 *   await viewer.loadModel(url, token);
 *   viewer.dispose();
 */ 

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { DRACOLoader } from 'three/addons/loaders/DRACOLoader.js';

const DRACO_DECODER_PATH = 'https://www.gstatic.com/draco/versioned/decoders/1.5.6/';

// Single shared DRACOLoader instance — avoids re-fetching WASM on every model load
const _sharedDraco = new DRACOLoader();
_sharedDraco.setDecoderPath(DRACO_DECODER_PATH);
_sharedDraco.preload();

export class ModelViewer3D {
    /**
     * @param {HTMLElement} container - The DOM element to render into
     * @param {object} options
     * @param {function} [options.onProgress] - (percent:number) => void
     * @param {function} [options.onError]    - (err:Error) => void
     * @param {function} [options.onLoad]     - (gltf) => void
     * @param {boolean}  [options.autoRotate] - Start with auto-rotation (default: true)
     * @param {number}   [options.bgColor]    - Hex background colour (default: 0x0a0a1a)
     */
    constructor(container, options = {}) {
        this.container = container;
        this.opts = {
            onProgress: options.onProgress || (() => { }),
            onError: options.onError || ((e) => console.error('[Viewer3D]', e)),
            onLoad: options.onLoad || (() => { }),
            autoRotate: options.autoRotate !== undefined ? options.autoRotate : true,
            bgColor: options.bgColor !== undefined ? options.bgColor : 0x0a0a1a,
        };

        this.scene = null;
        this.camera = null;
        this.renderer = null;
        this.controls = null;
        this.model = null;
        this.axesHelper = null;
        this._animId = null;
        this._blobUrl = null;

        this.wireframeOn = false;
        this.axesOn = false;
        this._userInteracted = false;
        this._disposed = false;
        this.labelsOn = false;
        this.guidedTourActive = false;
        this.voiceEnabled = false;
        this._labels = [];
        this._tourSteps = [];
        this._currentTourStep = 0;

        this._init();
    }

    /* ─── Private ────────────────────────────────────────────────── */

    _init() {
        const w = this.container.clientWidth || 800;
        const h = this.container.clientHeight || 600;

        // Scene
        this.scene = new THREE.Scene();
        this.scene.background = new THREE.Color(this.opts.bgColor);
        this.scene.fog = new THREE.FogExp2(this.opts.bgColor, 0.02);

        // Camera
        this.camera = new THREE.PerspectiveCamera(45, w / h, 0.01, 2000);
        this.camera.position.set(0, 1.5, 5);

        // Renderer
        this.renderer = new THREE.WebGLRenderer({
            antialias: true,
            alpha: false,
            powerPreference: 'high-performance',
        });
        this.renderer.setSize(w, h);
        this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        this.renderer.shadowMap.enabled = true;
        this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
        this.renderer.outputColorSpace = THREE.SRGBColorSpace;
        this.renderer.toneMapping = THREE.ACESFilmicToneMapping;
        this.renderer.toneMappingExposure = 1.2;

        this.container.innerHTML = '';
        this.container.appendChild(this.renderer.domElement);

        // Lights
        this._addLights();

        // Controls
        this.controls = new OrbitControls(this.camera, this.renderer.domElement);

        // Enable smooth damping
        this.controls.enableDamping = true;
        this.controls.dampingFactor = 0.08;

        // Disable OrbitControls zoom — we handle it manually
        this.controls.enableZoom = false;
        this.controls.enableRotate = true;
        this.controls.enablePan = true;
        this.controls.rotateSpeed = 0.8;
        this.controls.panSpeed = 0.8;
        this.controls.screenSpacePanning = true;
        this.controls.minPolarAngle = 0;
        this.controls.maxPolarAngle = Math.PI;

        // Auto-rotate
        this.controls.autoRotate = this.opts.autoRotate;
        this.controls.autoRotateSpeed = 1.0;

        // ── Critical: tell browser NOT to intercept any touch on the canvas ──
        this.renderer.domElement.style.touchAction = 'none';
        this.renderer.domElement.style.userSelect = 'none';
        this.renderer.domElement.style.webkitUserSelect = 'none';

        // ── Stop auto-rotate on any interaction, resume after 4s idle ────────
        let idleTimer = null;
        this.controls.addEventListener('start', () => {
            this._userInteracted = true;
            this.controls.autoRotate = false;
            clearTimeout(idleTimer);
        });
        this.controls.addEventListener('end', () => {
            if (this.opts.autoRotate) {
                idleTimer = setTimeout(() => {
                    this.controls.autoRotate = true;
                }, 4000);
            }
        });


        // ── Normalised mouse-wheel zoom (desktop / trackpad) ─────────────────
        this._zoomStep = 0.08;
        this._zoomStepDef = 0.08;
        const ZOOM_THROTTLE = 16;
        let _lastWheelTime = 0;

        this._wheelHandler = (e) => {
            e.preventDefault();
            const now = performance.now();
            if (now - _lastWheelTime < ZOOM_THROTTLE) return;
            _lastWheelTime = now;
            const direction = e.deltaY > 0 ? 1 : -1;
            this._doZoom(direction * this._zoomStep);
        };
        this.renderer.domElement.addEventListener('wheel', this._wheelHandler, { passive: false });

        // ── Manual touch gesture handler ─────────────────────────────────────
        // OrbitControls r160 uses pointer events internally which can miss
        // touch events on some mobile browsers. We implement our own on top.
        let _touches = [];
        let _lastTouchDist = 0;   // for pinch zoom
        let _lastTouchX = 0;
        let _lastTouchY = 0;

        const _onTouchStart = (e) => {
            e.preventDefault();
            _touches = Array.from(e.touches);
            if (_touches.length === 1) {
                _lastTouchX = _touches[0].clientX;
                _lastTouchY = _touches[0].clientY;
                this.controls.autoRotate = false;
                clearTimeout(idleTimer);
            } else if (_touches.length === 2) {
                _lastTouchDist = Math.hypot(
                    _touches[0].clientX - _touches[1].clientX,
                    _touches[0].clientY - _touches[1].clientY
                );
                this.controls.autoRotate = false;
                clearTimeout(idleTimer);
            }
        };

        const _onTouchMove = (e) => {
            e.preventDefault();
            _touches = Array.from(e.touches);

            if (_touches.length === 1) {
                // ── 1 finger: rotate ─────────────────────────────────────────
                const dx = _touches[0].clientX - _lastTouchX;
                const dy = _touches[0].clientY - _lastTouchY;
                _lastTouchX = _touches[0].clientX;
                _lastTouchY = _touches[0].clientY;

                const rect = this.renderer.domElement.getBoundingClientRect();
                // Convert pixel delta to spherical angle delta (same as OrbitControls)
                const rotateSpeedFactor = this.controls.rotateSpeed;
                const thetaDelta = -(2 * Math.PI * dx / rect.width) * rotateSpeedFactor;
                const phiDelta = -(2 * Math.PI * dy / rect.height) * rotateSpeedFactor;

                // Apply rotation by directly manipulating the spherical offset
                // OrbitControls exposes no direct API, so we move via target-relative transform
                const camPos = this.camera.position.clone().sub(this.controls.target);

                // Horizontal rotation (around Y axis in world space)
                const cosTheta = Math.cos(thetaDelta);
                const sinTheta = Math.sin(thetaDelta);
                const x0 = camPos.x * cosTheta + camPos.z * sinTheta;
                const z0 = -camPos.x * sinTheta + camPos.z * cosTheta;
                camPos.x = x0;
                camPos.z = z0;

                // Vertical rotation (around the cross axis)
                const radius = camPos.length();
                const phi = Math.acos(Math.max(-1, Math.min(1, camPos.y / radius)));
                const newPhi = Math.max(
                    this.controls.minPolarAngle,
                    Math.min(this.controls.maxPolarAngle, phi + phiDelta)
                );
                const sinNewPhi = Math.sin(newPhi);
                const theta = Math.atan2(camPos.x, camPos.z);
                camPos.set(
                    radius * sinNewPhi * Math.sin(theta),
                    radius * Math.cos(newPhi),
                    radius * sinNewPhi * Math.cos(theta)
                );

                this.camera.position.copy(this.controls.target).add(camPos);
                this.camera.lookAt(this.controls.target);
                this.controls.update();

            } else if (_touches.length === 2) {
                // ── 2 fingers: pinch to zoom ────────────────────────────────
                const dist = Math.hypot(
                    _touches[0].clientX - _touches[1].clientX,
                    _touches[0].clientY - _touches[1].clientY
                );
                if (_lastTouchDist > 0) {
                    const delta = (_lastTouchDist - dist) / _lastTouchDist;
                    this._doZoom(delta * 1.5);
                }
                _lastTouchDist = dist;
            }
        };

        const _onTouchEnd = (e) => {
            _touches = Array.from(e.touches);
            _lastTouchDist = 0;
            if (this.opts.autoRotate) {
                idleTimer = setTimeout(() => {
                    this.controls.autoRotate = true;
                }, 4000);
            }
        };

        const canvas = this.renderer.domElement;
        canvas.addEventListener('touchstart', _onTouchStart, { passive: false });
        canvas.addEventListener('touchmove', _onTouchMove, { passive: false });
        canvas.addEventListener('touchend', _onTouchEnd, { passive: true });
        canvas.addEventListener('touchcancel', _onTouchEnd, { passive: true });

        // Store refs for dispose
        this._touchHandlers = { _onTouchStart, _onTouchMove, _onTouchEnd };



        // Resize observer
        this._ro = new ResizeObserver(() => this._onResize());
        this._ro.observe(this.container);

        // Grid
        const grid = new THREE.GridHelper(20, 20, 0x444466, 0x222244);
        grid.material.opacity = 0.15;
        grid.material.transparent = true;
        this.scene.add(grid);

        // Start loop
        this._animate();
    }

    _addLights() {
        // Store light references for potential adjustments
        this.lights = {};

        // Ambient light - provides base illumination, prevents pure black shadows
        const ambient = new THREE.AmbientLight(0xffffff, 0.7);
        this.scene.add(ambient);
        this.lights.ambient = ambient;

        // Main key light - primary directional light from top-right
        const key = new THREE.DirectionalLight(0xffffff, 2.2);
        key.position.set(8, 12, 8);
        key.castShadow = true;
        key.shadow.mapSize.width = 1024;
        key.shadow.mapSize.height = 1024;
        key.shadow.camera.near = 0.1;
        key.shadow.camera.far = 200;
        key.shadow.camera.left = -30;
        key.shadow.camera.right = 30;
        key.shadow.camera.top = 30;
        key.shadow.camera.bottom = -30;
        key.shadow.bias = -0.0001;
        key.shadow.normalBias = 0.02;
        this.scene.add(key);
        this.lights.key = key;

        // Fill light - soft light from opposite side to reduce harsh shadows
        const fill = new THREE.DirectionalLight(0xffffff, 1.0);
        fill.position.set(-8, 6, -6);
        this.scene.add(fill);
        this.lights.fill = fill;

        // Rim/back light - adds depth and separation from background with warm tone
        const rim = new THREE.DirectionalLight(0xffeebb, 0.8);
        rim.position.set(0, 8, -10);
        this.scene.add(rim);
        this.lights.rim = rim;

        // Hemisphere light - simulates sky and ground reflection
        const hemisphere = new THREE.HemisphereLight(0xffffff, 0x2a2a50, 0.5);
        this.scene.add(hemisphere);
        this.lights.hemisphere = hemisphere;

        // Additional point light for extra detail and warmth
        const point = new THREE.PointLight(0xffd700, 0.4, 100);
        point.position.set(-10, 8, 10);
        this.scene.add(point);
        this.lights.point = point;
    }

    _animate() {
        if (this._disposed) return;
        this._animId = requestAnimationFrame(() => this._animate());
        this.controls.update();
        if (this.labelsOn) this._updateLabels();
        this.renderer.render(this.scene, this.camera);
    }

    _onResize() {
        const w = this.container.clientWidth;
        const h = this.container.clientHeight;
        if (!w || !h) return;
        this.camera.aspect = w / h;
        this.camera.updateProjectionMatrix();
        this.renderer.setSize(w, h);
    }

    _fitCamera(object) {
        const box = new THREE.Box3().setFromObject(object);
        const center = box.getCenter(new THREE.Vector3());
        const size = box.getSize(new THREE.Vector3());
        const maxDim = Math.max(size.x, size.y, size.z);

        // Normalise to fit in ~3 world units
        const scale = 3 / maxDim;
        object.scale.multiplyScalar(scale);

        // Re-compute after scale
        box.setFromObject(object);
        box.getCenter(center);
        object.position.sub(center);

        // Position camera to see the whole model
        const fovRad = this.camera.fov * (Math.PI / 180);
        let dist = (maxDim * scale * 1.5) / (2 * Math.tan(fovRad / 2));
        dist = Math.max(dist, 2);
        this.camera.position.set(0, (size.y * scale) * 0.3, dist);
        this.camera.near = Math.max(dist * 0.01, 0.01);
        this.camera.far = Math.min(dist * 100, 2000);
        this.camera.updateProjectionMatrix();

        this.controls.target.set(0, 0, 0);
        // Wide zoom limits for all models - 40× closer, 70× farther
        this.controls.minDistance = Math.max(dist * 0.025, 0.05);
        this.controls.maxDistance = Math.max(dist * 70, 140);
        this.controls.update();

        // Store camera defaults for reset
        this._defaultCamPos = this.camera.position.clone();
        this._defaultTarget = this.controls.target.clone();
    }

    /* ─── Public API ─────────────────────────────────────────────── */

    /**
     * Load a GLB model.
     * @param {string} url    - URL to the GLB file
     * @param {string} token  - JWT token for Authorization header (or null for open URLs)
     */
    async loadModel(url, token = null) {
        // Remove previous model
        if (this.model) {
            this.scene.remove(this.model);
            this.model = null;
        }
        if (this._blobUrl) {
            URL.revokeObjectURL(this._blobUrl);
            this._blobUrl = null;
        }

        const loader = new GLTFLoader();
        loader.setDRACOLoader(_sharedDraco);

        if (token) {
            // Single fetch with auth header — stream progress, then parse in-memory
            // This avoids the previous double-download (blob fetch + GLTFLoader re-fetch)
            try {
                const resp = await fetch(url, {
                    headers: { Authorization: `Bearer ${token}` }
                });
                if (!resp.ok) throw new Error(`HTTP ${resp.status}: ${resp.statusText}`);

                // Stream with progress reporting
                const contentLength = resp.headers.get('Content-Length');
                const total = contentLength ? parseInt(contentLength, 10) : 0;
                const reader = resp.body.getReader();
                const chunks = [];
                let received = 0;

                while (true) {
                    const { done, value } = await reader.read();
                    if (done) break;
                    chunks.push(value);
                    received += value.length;
                    if (total > 0) {
                        this.opts.onProgress(Math.round((received / total) * 85));
                    } else {
                        // Unknown size — pulse progress
                        this.opts.onProgress(Math.min(85, Math.round((received / 5_000_000) * 85)));
                    }
                }

                // Combine chunks into one ArrayBuffer
                const buffer = new Uint8Array(received);
                let offset = 0;
                for (const chunk of chunks) { buffer.set(chunk, offset); offset += chunk.length; }
                this.opts.onProgress(90);

                loader.parse(
                    buffer.buffer,
                    '',
                    (gltf) => {
                        this._onGLTFLoaded(gltf);
                        this.opts.onProgress(100);
                        this.opts.onLoad(gltf);
                    },
                    (err) => this.opts.onError(err)
                );
            } catch (err) {
                this.opts.onError(err);
            }
        } else {
            // No auth — let GLTFLoader stream directly (fastest path)
            loader.load(
                url,
                (gltf) => {
                    this._onGLTFLoaded(gltf);
                    this.opts.onProgress(100);
                    this.opts.onLoad(gltf);
                },
                (event) => {
                    if (event.total > 0) {
                        this.opts.onProgress(Math.round((event.loaded / event.total) * 100));
                    }
                },
                (err) => this.opts.onError(err)
            );
        }
    }

    /** Shared post-load setup for both parse() and load() paths */
    _onGLTFLoaded(gltf) {
        this.model = gltf.scene;
        this.model.traverse((child) => {
            if (!child.isMesh) return;
            child.castShadow = true;
            child.receiveShadow = true;
            const mats = Array.isArray(child.material) ? child.material : (child.material ? [child.material] : []);
            mats.forEach(mat => {
                mat.side = THREE.DoubleSide;
                const colorTextures = ['map', 'emissiveMap'];
                const allTextures = [...colorTextures, 'normalMap', 'roughnessMap', 'metalnessMap', 'aoMap', 'alphaMap'];
                allTextures.forEach(name => {
                    const tex = mat[name];
                    if (!tex) return;
                    if (colorTextures.includes(name)) tex.colorSpace = THREE.SRGBColorSpace;
                    tex.anisotropy = this.renderer.capabilities.getMaxAnisotropy();
                    tex.needsUpdate = true;
                });
                if (mat.isMeshStandardMaterial) {
                    mat.roughness = Math.max(0, Math.min(1, mat.roughness ?? 0.5));
                    mat.metalness = Math.max(0, Math.min(1, mat.metalness ?? 0.5));
                    mat.envMapIntensity = 1.0;
                }
                mat.needsUpdate = true;
            });
        });
        this._fitCamera(this.model);
        this.scene.add(this.model);
    }


    /** Internal: move camera along its direction vector by a fractional step.
     *  step > 0 = zoom out, step < 0 = zoom in. */
    _doZoom(step) {
        const target = this.controls.target;
        const camPos = this.camera.position;
        const dist = camPos.distanceTo(target);
        const newDist = Math.max(
            this.controls.minDistance || 0.1,
            Math.min(
                this.controls.maxDistance || 1000,
                dist * (1 + step)
            )
        );

        const dir = camPos.clone().sub(target).normalize();
        this.camera.position.copy(target).addScaledVector(dir, newDist);
        this.controls.update();
    }

    /** Toggle wireframe mode on all meshes */
    toggleWireframe() {
        if (!this.model) return;
        this.wireframeOn = !this.wireframeOn;
        this.model.traverse((child) => {
            if (child.isMesh && child.material) {
                const mats = Array.isArray(child.material) ? child.material : [child.material];
                mats.forEach(m => { m.wireframe = this.wireframeOn; });
            }
        });
        return this.wireframeOn;
    }

    /** Toggle XYZ axes helper */
    toggleAxes() {
        this.axesOn = !this.axesOn;
        if (this.axesOn) {
            this.axesHelper = new THREE.AxesHelper(4);
            this.scene.add(this.axesHelper);
        } else if (this.axesHelper) {
            this.scene.remove(this.axesHelper);
            this.axesHelper = null;
        }
        return this.axesOn;
    }

    /** Reset camera to the auto-computed position after last load */
    resetView() {
        if (!this._defaultCamPos) {
            this.camera.position.set(0, 1.5, 5);
            this.controls.target.set(0, 0, 0);
        } else {
            this.camera.position.copy(this._defaultCamPos);
            this.controls.target.copy(this._defaultTarget);
        }
        this.controls.update();
    }

    /** Toggle browser fullscreen on the container element */
    toggleFullscreen() {
        if (!document.fullscreenElement) {
            this.container.requestFullscreen?.();
        } else {
            document.exitFullscreen?.();
        }
    }

    /** Toggle labels on model parts */
    toggleLabels() {
        if (!this.model) return;
        this.labelsOn = !this.labelsOn;

        if (this.labelsOn) {
            // Create simple labels for major parts (can be enhanced with model metadata)
            this.model.traverse((child) => {
                if (child.isMesh && child.name && child.name.length > 0) {
                    const label = document.createElement('div');
                    label.className = 'model-label';
                    label.textContent = child.name;
                    label.style.cssText = `
                        position: absolute;
                        background: rgba(99, 102, 241, 0.9);
                        color: white;
                        padding: 4px 8px;
                        border-radius: 4px;
                        font-size: 12px;
                        pointer-events: none;
                        z-index: 1000;
                    `;
                    this.container.appendChild(label);
                    this._labels.push({ element: label, mesh: child });
                }
            });
            this._updateLabels();
        } else {
            this._labels.forEach(l => l.element.remove());
            this._labels = [];
        }
        return this.labelsOn;
    }

    _updateLabels() {
        if (!this.labelsOn || !this.model) return;
        this._labels.forEach(({ element, mesh }) => {
            const vector = mesh.position.clone();
            vector.project(this.camera);
            const x = (vector.x * 0.5 + 0.5) * this.container.clientWidth;
            const y = (-vector.y * 0.5 + 0.5) * this.container.clientHeight;
            element.style.left = x + 'px';
            element.style.top = y + 'px';
            element.style.display = vector.z > 1 ? 'none' : 'block';
        });
    }

    /** Start guided tour through model viewpoints */
    startGuidedTour(steps = null) {
        if (!this.model) return;
        this.guidedTourActive = true;
        this._currentTourStep = 0;

        if (!steps) {
            // Default tour: front, side, top, back
            const box = new THREE.Box3().setFromObject(this.model);
            const center = box.getCenter(new THREE.Vector3());
            const size = box.getSize(new THREE.Vector3());
            const maxDim = Math.max(size.x, size.y, size.z);
            const dist = maxDim * 2;

            this._tourSteps = [
                { pos: [0, center.y * 0.3, dist], target: center, label: 'Front View' },
                { pos: [dist, center.y * 0.3, 0], target: center, label: 'Right Side' },
                { pos: [0, dist, center.y * 0.3], target: center, label: 'Top View' },
                { pos: [0, center.y * 0.3, -dist], target: center, label: 'Back View' }
            ];
        } else {
            this._tourSteps = steps;
        }

        this._goToTourStep(0);
    }

    _goToTourStep(step) {
        if (step >= this._tourSteps.length) {
            this.guidedTourActive = false;
            return;
        }
        const tourStep = this._tourSteps[step];
        this.camera.position.set(...tourStep.pos);
        this.controls.target.set(...tourStep.target);
        this.controls.update();
        this._currentTourStep = step;

        // Show label if available
        if (tourStep.label) {
            const label = document.createElement('div');
            label.textContent = tourStep.label;
            label.style.cssText = `
                position: absolute;
                top: 20px;
                left: 50%;
                transform: translateX(-50%);
                background: rgba(99, 102, 241, 0.9);
                color: white;
                padding: 12px 24px;
                border-radius: 8px;
                font-size: 14px;
                z-index: 2000;
                pointer-events: none;
            `;
            this.container.appendChild(label);
            setTimeout(() => label.remove(), 2000);
        }

        // Auto-advance after 3 seconds
        setTimeout(() => {
            if (this.guidedTourActive) {
                this._goToTourStep(step + 1);
            }
        }, 3000);
    }

    /** Toggle voice explanation (text-to-speech) */
    toggleVoice(text = null) {
        this.voiceEnabled = !this.voiceEnabled;

        if (this.voiceEnabled && text && 'speechSynthesis' in window) {
            const utterance = new SpeechSynthesisUtterance(text);
            utterance.rate = 0.9;
            utterance.pitch = 1;
            speechSynthesis.speak(utterance);
        } else if (!this.voiceEnabled) {
            speechSynthesis.cancel();
        }

        return this.voiceEnabled;
    }

    /** Set zoom speed — fraction of current distance moved per scroll tick.
     *  Default: 0.08 (8%).  Use a higher value (e.g. 0.20) for large models. */
    setZoomStep(step) {
        this._zoomStep = Math.max(0.01, Math.min(step, 0.95));
    }

    /** Restore the default zoom step (8%). */
    resetZoomStep() {
        this._zoomStep = this._zoomStepDef;
    }

    /** Pause / resume auto-rotation manually */
    setAutoRotate(val) {
        this.opts.autoRotate = val;
        this.controls.autoRotate = val;
    }

    /** Tear down everything */
    dispose() {
        this._disposed = true;
        cancelAnimationFrame(this._animId);
        this._ro?.disconnect();

        if (this._blobUrl) URL.revokeObjectURL(this._blobUrl);

        // Dispose all geometries / materials in the model
        this.model?.traverse((child) => {
            if (child.isMesh) {
                child.geometry?.dispose();
                const mats = Array.isArray(child.material) ? child.material : [child.material];
                mats.forEach(m => {
                    Object.values(m).forEach(v => { if (v?.isTexture) v.dispose(); });
                    m.dispose?.();
                });
            }
        });

        // Remove custom wheel handler before disposing
        const canvas = this.renderer?.domElement;
        if (this._wheelHandler && canvas) {
            canvas.removeEventListener('wheel', this._wheelHandler);
        }
        // Remove touch handlers
        if (this._touchHandlers && canvas) {
            canvas.removeEventListener('touchstart', this._touchHandlers._onTouchStart);
            canvas.removeEventListener('touchmove', this._touchHandlers._onTouchMove);
            canvas.removeEventListener('touchend', this._touchHandlers._onTouchEnd);
            canvas.removeEventListener('touchcancel', this._touchHandlers._onTouchEnd);
        }
        this.controls?.dispose();
        this.renderer?.dispose();
        this.container.innerHTML = '';
    }
}
