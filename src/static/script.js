document.addEventListener('DOMContentLoaded', () => {
    
    // --- Navigation ---
    const navBtns = document.querySelectorAll('.nav-btn');
    const views = document.querySelectorAll('.view');
    
    navBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            navBtns.forEach(b => b.classList.remove('active'));
            views.forEach(v => v.classList.remove('active'));
            
            btn.classList.add('active');
            document.getElementById(btn.dataset.target).classList.add('active');
            
            if (btn.dataset.target === 'profiles') loadConfig();
            if (btn.dataset.target === 'proxies-view') loadConfig();
            if (btn.dataset.target === 'settings') loadConfig();
        });
    });

    // --- State ---
    let appConfig = null;
    let ws = null;

    // --- API & WebSocket ---
    function connectWS() {
        const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
        ws = new WebSocket(`${protocol}//${window.location.host}/ws`);
        
        ws.onmessage = (event) => {
            const msg = JSON.parse(event.data);
            if (msg.type === 'log') {
                appendLog(msg.data);
            } else if (msg.type === 'status') {
                updateStatus(msg.data);
            }
        };
        
        ws.onclose = () => {
            setTimeout(connectWS, 2000);
        };
    }
    connectWS();

    async function fetchAPI(endpoint, method = 'GET', body = null) {
        const options = { method, headers: {} };
        if (body) {
            options.headers['Content-Type'] = 'application/json';
            options.body = JSON.stringify(body);
        }
        const res = await fetch(endpoint, options);
        return await res.json();
    }

    async function loadConfig() {
        appConfig = await fetchAPI('/api/config');
        renderProxies();
        renderProfiles();
        renderSettings();
    }
    
    async function saveConfig() {
        await fetchAPI('/api/config', 'POST', appConfig);
    }

    // --- Monitor / Engine ---
    const btnLaunch = document.getElementById('btn-launch');
    const btnShutdown = document.getElementById('btn-shutdown');
    const btnSprint = document.getElementById('btn-sprint');
    const sprintUrl = document.getElementById('sprint-url');
    const mockToggle = document.getElementById('mock-toggle');
    const logOutput = document.getElementById('log-output');
    const statusText = document.getElementById('status-text');
    const statusIndicator = document.querySelector('.status-indicator');

    function appendLog(text) {
        logOutput.textContent += text + '\n';
        logOutput.scrollTop = logOutput.scrollHeight;
    }

    document.getElementById('btn-clear-logs').addEventListener('click', () => {
        logOutput.textContent = '';
    });

    function updateStatus(data) {
        if (data.state === 'idle') {
            statusText.textContent = 'Idle';
            statusIndicator.style.backgroundColor = 'var(--text-secondary)';
            statusIndicator.style.boxShadow = '0 0 8px currentColor';
            btnLaunch.disabled = false;
            btnShutdown.disabled = true;
            btnSprint.disabled = true;
        } else if (data.state === 'launching') {
            statusText.textContent = 'Launching...';
            statusIndicator.style.backgroundColor = 'var(--warning)';
            statusIndicator.style.boxShadow = '0 0 8px currentColor';
            btnLaunch.disabled = true;
            btnShutdown.disabled = false;
            btnSprint.disabled = true;
        } else if (data.state === 'ready') {
            statusText.textContent = `Ready (${data.auth_count || 0} instances)`;
            statusIndicator.style.backgroundColor = 'var(--success)';
            statusIndicator.style.boxShadow = '0 0 8px currentColor';
            btnLaunch.disabled = true;
            btnShutdown.disabled = false;
            btnSprint.disabled = false;
        } else if (data.state === 'error') {
            statusText.textContent = 'Error';
            statusIndicator.style.backgroundColor = 'var(--danger)';
            statusIndicator.style.boxShadow = '0 0 8px currentColor';
            btnLaunch.disabled = false;
            btnShutdown.disabled = true;
            btnSprint.disabled = true;
        }
    }

    btnLaunch.addEventListener('click', async () => {
        appendLog('[ENGINE] Launch requested...');
        const res = await fetchAPI('/api/launch', 'POST', { mock: mockToggle.checked });
        if (res && res.status === 'already_running') {
            appendLog('[ENGINE] Engine is already running.');
        }
    });

    btnShutdown.addEventListener('click', async () => {
        appendLog('[ENGINE] Shutdown requested...');
        await fetchAPI('/api/shutdown', 'POST');
    });

    btnSprint.addEventListener('click', async () => {
        const url = sprintUrl.value.trim();
        if (!url || !url.startsWith('http')) {
            alert('Please enter a valid URL starting with http(s)://');
            return;
        }
        btnSprint.disabled = true;
        await fetchAPI('/api/sprint', 'POST', { url });
    });

    // --- Profiles ---
    const profilesList = document.getElementById('profiles-list');
    const modalAddProfile = document.getElementById('modal-add-profile');

    function renderProfiles() {
        if (!appConfig) return;
        profilesList.innerHTML = '';
        
        appConfig.instances.forEach((inst, index) => {
            const proxy = inst.proxy_id ? appConfig.proxies.find(p => p.id === inst.proxy_id) : null;
            const card = document.createElement('div');
            card.className = 'card profile-card';
            card.innerHTML = `
                <h3>
                    <span>${inst.id}</span>
                </h3>
                <div class="info">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"></path><circle cx="12" cy="7" r="4"></circle></svg>
                    User: ${inst.credentials.user}
                </div>
                <div class="info">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><rect x="2" y="3" width="20" height="14" rx="2" ry="2"></rect><line x1="8" y1="21" x2="16" y2="21"></line><line x1="12" y1="17" x2="12" y2="21"></line></svg>
                    Viewport: ${inst.viewport.width}x${inst.viewport.height}
                </div>
                <div class="info" style="font-family: monospace; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 250px;" title="${inst.user_agent}">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M2 12h20"></path><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path></svg>
                    UA: ${inst.user_agent}
                </div>
                ${proxy ? `
                <div class="info">
                    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="2" y1="12" x2="22" y2="12"></line><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"></path></svg>
                    Proxy: ${proxy.server}
                </div>` : ''}
                <div class="profile-actions">
                    <button class="btn" style="margin-right: 8px; background: rgba(255,255,255,0.1);" onclick="editProfile(${index})">Edit</button>
                    <button class="btn danger" onclick="deleteProfile(${index})">Delete</button>
                </div>
            `;
            profilesList.appendChild(card);
        });
    }

    window.deleteProfile = async (index) => {
        if(confirm("Are you sure you want to delete this profile?")) {
            appConfig.instances.splice(index, 1);
            await saveConfig();
            renderProfiles();
        }
    };

    function populateProxyDropdown(selectEl, selectedId) {
        selectEl.innerHTML = '<option value="">-- No Proxy (Direct) --</option>';
        if (!appConfig.proxies) return;
        appConfig.proxies.forEach(p => {
            const opt = document.createElement('option');
            opt.value = p.id;
            opt.textContent = p.server;
            if (p.id === selectedId) opt.selected = true;
            selectEl.appendChild(opt);
        });
    }

    function generateUserAgent() {
        const major = Math.floor(Math.random() * 20) + 110; 
        const build = Math.floor(Math.random() * 6000) + 4000;
        const patch = Math.floor(Math.random() * 200) + 50;
        return `Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/${major}.0.${build}.${patch} Safari/537.36`;
    }

    document.getElementById('new-prof-ua-mode').addEventListener('change', (e) => {
        const mode = e.target.value;
        document.getElementById('ua-custom-builder').style.display = mode === 'custom' ? 'block' : 'none';
        document.getElementById('new-prof-ua').style.display = mode === 'manual' ? 'block' : 'none';
        document.getElementById('new-prof-ua-help').style.display = mode === 'random' ? 'block' : 'none';
    });

    function buildCustomUA(os, browser) {
        let osStr = "";
        let isMobile = false;
        
        // --- OS Parsing ---
        if (os.startsWith("win")) {
            if (os === "win11" || os === "win10") osStr = "Windows NT 10.0; Win64; x64";
            else if (os === "win8") osStr = "Windows NT 6.3; Win64; x64";
            else if (os === "win7") osStr = "Windows NT 6.1; Win64; x64";
        } 
        else if (os.startsWith("mac")) {
            if (os === "mac-silicon") osStr = "Macintosh; ARM Mac OS X 10_15_7";
            else osStr = "Macintosh; Intel Mac OS X 10_15_7";
        } 
        else if (os === "iphone") {
            const v = Math.floor(Math.random() * 4) + 14;
            osStr = `iPhone; CPU iPhone OS ${v}_0 like Mac OS X`;
            isMobile = true;
        } 
        else if (os === "ipad") {
            const v = Math.floor(Math.random() * 4) + 14;
            osStr = `iPad; CPU OS ${v}_0 like Mac OS X`;
            isMobile = true;
        } 
        else if (os === "linux-ubuntu") osStr = "X11; Ubuntu; Linux x86_64";
        else if (os === "linux-fedora") osStr = "X11; Fedora; Linux x86_64";
        else if (os === "cros") osStr = "X11; CrOS x86_64 14526.89.0";
        else if (os.startsWith("android")) {
            const v = Math.floor(Math.random() * 5) + 10;
            let device = "SM-S908B"; // Samsung
            if (os === "android-pixel") device = "Pixel 7 Pro";
            else if (os === "android-oneplus") device = "IN2023";
            else if (os === "android-xiaomi") device = "2201117TG";
            osStr = `Linux; Android ${v}; ${device}`;
            isMobile = true;
        }

        // --- Browser Parsing ---
        let engineStr = "AppleWebKit/537.36 (KHTML, like Gecko)";
        let browserStr = "";
        let mobileStr = isMobile ? "Mobile " : "";
        const cV = Math.floor(Math.random() * 20) + 110; // Chrome base version
        
        if (browser === "chrome") {
            browserStr = `Chrome/${cV}.0.0.0 ${mobileStr}Safari/537.36`;
        } else if (browser === "firefox") {
            engineStr = "Gecko/20100101";
            browserStr = isMobile ? `Firefox/${cV}.0 Mobile` : `Firefox/${cV}.0`;
        } else if (browser === "safari") {
            const v = Math.floor(Math.random() * 3) + 15;
            browserStr = `Version/${v}.0 ${mobileStr}Safari/605.1.15`;
        } else if (browser === "edge") {
            browserStr = `Chrome/${cV}.0.0.0 ${mobileStr}Safari/537.36 Edg/${cV}.0.0.0`;
        } else if (browser === "opera") {
            const oV = cV - 15;
            browserStr = `Chrome/${cV}.0.0.0 ${mobileStr}Safari/537.36 OPR/${oV}.0.0.0`;
        } else if (browser === "brave") {
            browserStr = `Chrome/${cV}.0.0.0 ${mobileStr}Safari/537.36`;
        } else if (browser === "vivaldi") {
            browserStr = `Chrome/${cV}.0.0.0 ${mobileStr}Safari/537.36 Vivaldi/6.5.3206.50`;
        } else if (browser === "yandex") {
            browserStr = `Chrome/${cV}.0.0.0 ${mobileStr}Safari/537.36 YaBrowser/24.1.0.0`;
        } else if (browser === "uc") {
            browserStr = `Chrome/${cV}.0.0.0 Mobile Safari/537.36 UCBrowser/13.4.0.1306`;
        } else if (browser === "samsung") {
            browserStr = `Chrome/${cV}.0.0.0 Mobile Safari/537.36 SamsungBrowser/23.0`;
        }

        return `Mozilla/5.0 (${osStr}) ${engineStr} ${browserStr}`;
    }

    let editingIndex = -1;

    document.getElementById('btn-add-profile').addEventListener('click', () => {
        editingIndex = -1;
        document.getElementById('modal-title').textContent = "Add New Profile";
        document.getElementById('new-prof-id').value = "";
        document.getElementById('new-prof-user').value = "";
        document.getElementById('new-prof-pass').value = "";
        document.getElementById('new-prof-ua-mode').value = "random";
        document.getElementById('new-prof-ua').value = "";
        document.getElementById('new-prof-ua').style.display = "none";
        document.getElementById('ua-custom-builder').style.display = "none";
        document.getElementById('new-prof-ua-help').style.display = "block";
        populateProxyDropdown(document.getElementById('new-prof-proxy-id'), null);
        modalAddProfile.classList.add('active');
    });

    window.editProfile = (index) => {
        editingIndex = index;
        const prof = appConfig.instances[index];
        document.getElementById('modal-title').textContent = "Edit Profile";
        document.getElementById('new-prof-id').value = prof.id || "";
        document.getElementById('new-prof-user').value = prof.credentials.user || "";
        document.getElementById('new-prof-pass').value = (prof.credentials.pass || prof.credentials.pass_) || "";
        document.getElementById('new-prof-ua-mode').value = "manual";
        document.getElementById('new-prof-ua').value = prof.user_agent || "";
        document.getElementById('new-prof-ua').style.display = "block";
        document.getElementById('ua-custom-builder').style.display = "none";
        document.getElementById('new-prof-ua-help').style.display = "none";
        populateProxyDropdown(document.getElementById('new-prof-proxy-id'), prof.proxy_id);
        modalAddProfile.classList.add('active');
    };

    document.getElementById('btn-cancel-profile').addEventListener('click', () => {
        modalAddProfile.classList.remove('active');
    });

    document.getElementById('btn-save-profile').addEventListener('click', async () => {
        const id = document.getElementById('new-prof-id').value.trim();
        const user = document.getElementById('new-prof-user').value.trim();
        const pass = document.getElementById('new-prof-pass').value.trim();
        const proxyId = document.getElementById('new-prof-proxy-id').value || null;
        
        let ua = "";
        const uaMode = document.getElementById('new-prof-ua-mode').value;
        if (uaMode === 'random') {
            ua = generateUserAgent();
        } else if (uaMode === 'custom') {
            const os = document.getElementById('ua-build-os').value;
            const browser = document.getElementById('ua-build-browser').value;
            ua = buildCustomUA(os, browser);
        } else if (uaMode === 'manual') {
            ua = document.getElementById('new-prof-ua').value.trim();
        }

        if(!id || !user || !pass) return alert("Please fill required fields");
        if(uaMode === 'manual' && !ua) return alert("Please enter a custom User Agent");

        if (editingIndex !== -1) {
            const inst = appConfig.instances[editingIndex];
            inst.id = id;
            inst.credentials.user = user;
            inst.credentials.pass = pass;
            inst.proxy_id = proxyId;
            inst.user_agent = ua;
        } else {
            const vw = [1280, 1366, 1440, 1536, 1920][Math.floor(Math.random()*5)] + Math.floor(Math.random()*5 - 2);
            const vh = [720, 768, 900, 864, 1080][Math.floor(Math.random()*5)] + Math.floor(Math.random()*5 - 2);
    
            appConfig.instances.push({
                id,
                credentials: { user, pass: pass },
                user_agent: ua,
                proxy_id: proxyId,
                viewport: { width: vw, height: vh }
            });
        }

        await saveConfig();
        modalAddProfile.classList.remove('active');
        renderProfiles();
    });

    // --- Proxy Manager ---
    const proxiesList = document.getElementById('proxies-list');
    const modalAddProxy = document.getElementById('modal-add-proxy');

    function renderProxies() {
        if (!appConfig || !appConfig.proxies) return;
        proxiesList.innerHTML = '';
        
        appConfig.proxies.forEach((p, index) => {
            const tr = document.createElement('tr');
            
            let statusBadge = '<span class="badge">Unknown</span>';
            if (p.status && p.status.includes('Working')) statusBadge = `<span class="badge working"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path><polyline points="22 4 12 14.01 9 11.01"></polyline></svg>${p.status}</span>`;
            else if (p.status === 'Offline') statusBadge = `<span class="badge offline"><svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><line x1="15" y1="9" x2="9" y2="15"></line><line x1="9" y1="9" x2="15" y2="15"></line></svg>Offline</span>`;
            else if (p.status === 'Checking') statusBadge = `<span class="badge checking">Checking...</span>`;

            tr.innerHTML = `
                <td>${p.server}</td>
                <td>${p.username || '-'}</td>
                <td>${p.password ? '••••••••' : '-'}</td>
                <td style="color:var(--text-secondary)">${p.last_checked || 'Never'}</td>
                <td>${statusBadge}</td>
                <td>${p.country ? `${p.country} - ${p.city}` : '-'}</td>
                <td>${p.latency_ms ? p.latency_ms + 'ms' : '-'}</td>
                <td>
                    <button class="btn-icon" title="Check Proxy" onclick="checkProxy('${p.id}')">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"></polyline></svg>
                    </button>
                    <button class="btn-icon" style="color:var(--danger)" title="Delete" onclick="deleteProxy(${index})">
                        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><polyline points="3 6 5 6 21 6"></polyline><path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"></path></svg>
                    </button>
                </td>
            `;
            proxiesList.appendChild(tr);
        });
    }

    window.deleteProxy = async (index) => {
        if(confirm("Delete this proxy?")) {
            appConfig.proxies.splice(index, 1);
            await saveConfig();
            renderProxies();
            renderProfiles();
        }
    };

    window.checkProxy = async (id) => {
        const p = appConfig.proxies.find(x => x.id === id);
        if(p) p.status = 'Checking';
        renderProxies();
        await fetchAPI('/api/proxies/check', 'POST', { proxy_ids: [id] });
        await loadConfig();
    };

    document.getElementById('btn-check-proxies').addEventListener('click', async () => {
        if(!appConfig.proxies.length) return;
        const ids = appConfig.proxies.map(p => p.id);
        appConfig.proxies.forEach(p => p.status = 'Checking');
        renderProxies();
        await fetchAPI('/api/proxies/check', 'POST', { proxy_ids: ids });
        await loadConfig();
    });

    document.getElementById('btn-add-proxy').addEventListener('click', () => {
        document.getElementById('new-proxy-url').value = "";
        document.getElementById('new-proxy-user').value = "";
        document.getElementById('new-proxy-pass').value = "";
        modalAddProxy.classList.add('active');
    });

    document.getElementById('btn-cancel-proxy').addEventListener('click', () => {
        modalAddProxy.classList.remove('active');
    });

    document.getElementById('btn-save-proxy').addEventListener('click', async () => {
        const server = document.getElementById('new-proxy-url').value.trim();
        const user = document.getElementById('new-proxy-user').value.trim();
        const pass = document.getElementById('new-proxy-pass').value.trim();
        if(!server) return alert("Proxy URL required");
        
        appConfig.proxies.push({
            id: 'proxy_' + Math.random().toString(36).substring(2,10),
            server: server,
            username: user || null,
            password: pass || null,
            status: null,
            last_checked: null,
            country: null,
            city: null,
            latency_ms: null
        });
        await saveConfig();
        modalAddProxy.classList.remove('active');
        renderProxies();
        renderProfiles();
    });

    // --- Settings ---
    function renderSettings() {
        if (!appConfig) return;
        document.getElementById('setting-login-url').value = appConfig.login_url;
        document.getElementById('setting-target-url').value = appConfig.target_url || "";
        document.getElementById('setting-stagger').value = appConfig.stagger_delay_s;
        document.getElementById('setting-concurrency').value = appConfig.settings.concurrency_limit;
        document.getElementById('setting-timeout').value = appConfig.settings.default_timeout_ms;
        document.getElementById('setting-headless').checked = appConfig.settings.headless;
        document.getElementById('setting-slowmo').value = appConfig.settings.slow_mo;
        
        document.getElementById('setting-sel-user').value = appConfig.login_selectors.username_field;
        document.getElementById('setting-sel-pass').value = appConfig.login_selectors.password_field;
        document.getElementById('setting-sel-btn').value = appConfig.login_selectors.submit_button;
    }

    document.getElementById('btn-save-settings').addEventListener('click', async () => {
        appConfig.login_url = document.getElementById('setting-login-url').value;
        appConfig.target_url = document.getElementById('setting-target-url').value.trim() || null;
        appConfig.stagger_delay_s = parseFloat(document.getElementById('setting-stagger').value);
        appConfig.settings.concurrency_limit = parseInt(document.getElementById('setting-concurrency').value);
        appConfig.settings.default_timeout_ms = parseInt(document.getElementById('setting-timeout').value);
        appConfig.settings.headless = document.getElementById('setting-headless').checked;
        appConfig.settings.slow_mo = parseInt(document.getElementById('setting-slowmo').value);
        
        appConfig.login_selectors.username_field = document.getElementById('setting-sel-user').value;
        appConfig.login_selectors.password_field = document.getElementById('setting-sel-pass').value;
        appConfig.login_selectors.submit_button = document.getElementById('setting-sel-btn').value;

        await saveConfig();
        alert('Settings saved!');
    });

    // Init
    loadConfig();
});
