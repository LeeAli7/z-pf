const API_BASE_URL = window.location.origin;

class ZIsxodApp {
    constructor() {
        this.tg = window.Telegram?.WebApp || null;
        this.user = null;
        try { this.token = localStorage.getItem('token'); } catch (e) { this.token = null; }
        this.providers = [];
        this.messages = [];
        this.currentScreen = 'loading';
        this.multimodalMode = 'vision';
        this.selectedFile = null;
        this.groupChatId = null;
        this.projects = [];
        this.activeProject = null;
        this.init();
    }

    async init() {
        try {
            if (!window.__tg_ready) {
                await new Promise(resolve => {
                    let waited = 0;
                    const check = () => {
                        if (window.__tg_ready || window.__tg_fallback || waited >= 3000) resolve();
                        else { waited += 100; setTimeout(check, 100); }
                    };
                    check();
                });
            }
            this.tg = window.Telegram?.WebApp || null;

            if (this.tg) {
                try { this.tg.ready(); this.tg.expand(); } catch (e) {}
            }

            this.user = this.tg?.initDataUnsafe?.user || null;

            if (this.user) {
                const el = document.getElementById('user-name');
                if (el) el.textContent = `Привет, ${this.user.first_name}!`;
                await this.authenticate();
            } else {
                const el = document.getElementById('user-name');
                if (el) el.textContent = 'Подключение...';
                await this.devAuth();
            }

            await this.loadProviders();
        } catch (e) {
            console.error('Init error:', e);
        } finally {
            this.navigate('home');
        }
    }

    async devAuth() {
        try {
            const params = new URLSearchParams(window.location.search);
            const tgId = params.get('tg_id') ? parseInt(params.get('tg_id')) : 999999;
            const controller = new AbortController();
            const timeout = setTimeout(() => controller.abort(), 5000);
            const resp = await fetch(`${API_BASE_URL}/auth/telegram`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                signal: controller.signal,
                body: JSON.stringify({
                    init_data: '',
                    user: { id: tgId, username: 'dev_user', first_name: 'Разработчик' }
                })
            });
            clearTimeout(timeout);
            if (!resp.ok) {
                this.token = null;
                try { localStorage.removeItem('token'); } catch (e) {}
                document.getElementById('user-name').textContent = 'Ошибка авторизации';
                return;
            }
            const data = await resp.json();
            if (data.token) {
                this.token = data.token;
                try { localStorage.setItem('token', data.token); } catch (e) {}
                const label = tgId === 999999 ? 'Режим разработки' : `Режим разработки (ID: ${tgId})`;
                document.getElementById('user-name').textContent = label;
            }
        } catch (e) {
            this.token = null;
            document.getElementById('user-name').textContent = 'API недоступен';
        }
    }

    async authenticate() {
        try {
            const controller = new AbortController();
            const timeout = setTimeout(() => controller.abort(), 5000);
            const resp = await fetch(`${API_BASE_URL}/auth/telegram`, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                signal: controller.signal,
                body: JSON.stringify({
                    init_data: this.tg?.initData || '',
                    user: this.user
                })
            });
            clearTimeout(timeout);
            if (!resp.ok) {
                this.token = null;
                try { localStorage.removeItem('token'); } catch (e) {}
                return;
            }
            const data = await resp.json();
            if (data.token) {
                this.token = data.token;
                try { localStorage.setItem('token', data.token); } catch (e) {}
            }
        } catch (e) {
            this.token = null;
            console.error('Auth error:', e);
        }
    }

    getHeaders() {
        return {
            'Content-Type': 'application/json',
            ...(this.token ? { 'Authorization': `Bearer ${this.token}` } : {})
        };
    }

    async api(path, options = {}) {
        const url = `${API_BASE_URL}${path}`;
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 10000);
        try {
            const resp = await fetch(url, {
                ...options,
                signal: controller.signal,
                headers: { ...this.getHeaders(), ...options.headers },
            });
            clearTimeout(timeout);
            if (!resp.ok) {
                const text = await resp.text();
                throw new Error(text || `HTTP ${resp.status}`);
            }
            return resp.json();
        } catch (e) {
            clearTimeout(timeout);
            throw e;
        }
    }

    async loadProviders() {
        try {
            this.providers = await this.api('/api/providers');
        } catch (e) {
            console.error('Providers load error:', e);
            this.providers = [];
        }
        this.renderProviders();
        this.updateProviderSelects();
    }

    navigate(screen) {
        document.querySelectorAll('.screen').forEach(s => s.classList.remove('active'));
        const el = document.getElementById(`${screen}-screen`);
        if (el) el.classList.add('active');
        this.currentScreen = screen;

        if (screen === 'home') {
            if (this.tg) { try { this.tg.BackButton.hide(); this.tg.MainButton.show(); } catch (e) {} }
        } else {
            if (this.tg) { try { this.tg.BackButton.show(); this.tg.MainButton.hide(); } catch (e) {} }
        }

        if (screen === 'providers') this.loadProviders();
        if (screen === 'chat') this.loadChatHistory();
        if (screen === 'compare') this.loadCompareProviders();
        if (screen === 'group') this.loadGroupMessages();
        if (screen === 'vibe') this.loadProjects();
    }

    showPopup(title, message) {
        try { this.tg.showPopup({ title, message }); } catch (e) { alert(`${title}: ${message}`); }
    }

    // ─── Providers ─────────────────────────────────────

    renderProviders() {
        const list = document.getElementById('providers-list');
        if (!this.providers.length) {
            list.innerHTML = '<div style="text-align:center;padding:40px;color:var(--tg-theme-hint-color)">Провайдеров нет. Нажмите + чтобы добавить.</div>';
            return;
        }
        list.innerHTML = this.providers.map(p => `
            <div class="provider-item">
                <div class="provider-info">
                    <h4>${p.name}</h4>
                    <span>${p.model} &middot; ${p.base_url.replace(/^https?:\/\//, '').split('/')[0]} ${p.is_active ? '●' : '○'}</span>
                </div>
                <div class="provider-actions">
                    <button onclick="app.editProvider('${p.id}')" title="Редактировать">✎</button>
                    <button class="delete" onclick="app.deleteProvider('${p.id}')" title="Удалить">🗑</button>
                </div>
            </div>
        `).join('');
    }

    updateProviderSelects() {
        const select = document.getElementById('chat-provider');
        select.innerHTML = '<option value="">Выберите провайдера...</option>' +
            this.providers.map(p => `<option value="${p.id}">${p.name} (${p.model})</option>`).join('');
    }

    showProviderForm() {
        const form = document.getElementById('provider-form');
        form.style.display = 'flex';
        form.querySelector('h3').textContent = 'Добавить провайдера';
        ['prov-name', 'prov-url', 'prov-key', 'prov-model'].forEach(id => document.getElementById(id).value = '');
        delete form.dataset.editId;
    }

    async editProvider(id) {
        const provider = this.providers.find(p => String(p.id) === String(id));
        if (!provider) return;
        const form = document.getElementById('provider-form');
        form.style.display = 'flex';
        form.querySelector('h3').textContent = 'Редактировать провайдера';
        form.dataset.editId = id;
        document.getElementById('prov-name').value = provider.name;
        document.getElementById('prov-url').value = provider.base_url;
        document.getElementById('prov-key').value = '';
        document.getElementById('prov-model').value = provider.model;
    }

    async saveProvider() {
        const data = {
            name: document.getElementById('prov-name').value.trim(),
            base_url: document.getElementById('prov-url').value.trim(),
            api_key: document.getElementById('prov-key').value.trim(),
            model: document.getElementById('prov-model').value.trim()
        };
        if (!data.name || !data.base_url || !data.api_key || !data.model) {
            this.showPopup('Ошибка', 'Заполните все поля');
            return;
        }

        const form = document.getElementById('provider-form');
        const editId = form.dataset.editId;
        const method = editId ? 'PUT' : 'POST';
        const url = editId ? `/api/providers/${editId}` : '/api/providers';

        try {
            await this.api(url, { method, body: JSON.stringify(data) });
            form.style.display = 'none';
            await this.loadProviders();
            this.showPopup('Готово', editId ? 'Провайдер обновлён!' : 'Провайдер добавлен!');
        } catch (e) {
            this.showPopup('Ошибка', 'Не удалось сохранить: ' + e.message);
        }
    }

    async deleteProvider(id) {
        try { if (this.tg?.showConfirm) await this.tg.showConfirm('Удалить провайдера?'); } catch (e) {}
        if (!confirm('Удалить провайдера?')) return;
        try {
            await this.api(`/api/providers/${id}`, { method: 'DELETE' });
            await this.loadProviders();
        } catch (e) {
            console.error(e);
        }
    }

    // ─── Chat ──────────────────────────────────────────

    async loadChatHistory() {
        try {
            const data = await this.api('/api/chat/history');
            this.messages = data.messages || [];
        } catch (e) {
            this.messages = [];
        }
        this.renderMessages();
    }

    renderMessages() {
        const container = document.getElementById('chat-messages');
        container.innerHTML = this.messages.map(m => `
            <div class="message ${m.role}">
                ${m.provider ? `<div class="message-provider">${m.provider}</div>` : ''}
                <div>${this.formatMessage(m.content)}</div>
                <div class="message-time">${new Date(m.timestamp).toLocaleTimeString()}</div>
            </div>
        `).join('');
        container.scrollTop = container.scrollHeight;
    }

    formatMessage(text) {
        if (!text) return '';
        return text
            .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/\*(.*?)\*/g, '<em>$1</em>')
            .replace(/`(.*?)`/g, '<code>$1</code>')
            .replace(/\n/g, '<br>');
    }

    async sendMessage() {
        const input = document.getElementById('chat-input');
        const text = input.value.trim();
        if (!text) return;
        const providerId = document.getElementById('chat-provider').value;
        if (!providerId) { this.showPopup('Ошибка', 'Выберите провайдера'); return; }

        this.messages.push({ id: Date.now(), role: 'user', content: text, timestamp: new Date().toISOString() });
        this.renderMessages();
        input.value = '';
        this.showTyping();

        try {
            const data = await this.api('/api/chat', {
                method: 'POST',
                body: JSON.stringify({ message: text, provider_id: providerId, history: this.messages.slice(-10) })
            });
            this.hideTyping();
            this.messages.push({
                id: Date.now() + 1, role: 'assistant', content: data.response,
                provider: data.provider_name, timestamp: new Date().toISOString()
            });
            this.renderMessages();
            if (this.tg) try { this.tg.HapticFeedback.notificationOccurred('success'); } catch (e) {}
        } catch (e) {
            this.hideTyping();
            this.messages.push({
                id: Date.now() + 1, role: 'assistant',
                content: 'Ошибка: ' + e.message, timestamp: new Date().toISOString()
            });
            this.renderMessages();
            if (this.tg) try { this.tg.HapticFeedback.notificationOccurred('error'); } catch (e) {}
        }
    }

    showTyping() {
        const container = document.getElementById('chat-messages');
        const t = document.createElement('div');
        t.className = 'typing'; t.id = 'typing-indicator';
        t.innerHTML = '<div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div>';
        container.appendChild(t);
        container.scrollTop = container.scrollHeight;
    }

    hideTyping() { const t = document.getElementById('typing-indicator'); if (t) t.remove(); }

    // ─── Compare ───────────────────────────────────────

    loadCompareProviders() {
        const list = document.getElementById('compare-provider-list');
        if (!this.providers.length) {
            list.innerHTML = '<p style="color:var(--tg-theme-hint-color)">Сначала добавьте провайдеров</p>';
            return;
        }
        list.innerHTML = this.providers.map(p => `
            <label class="checkbox-item"><input type="checkbox" value="${p.id}" class="compare-checkbox"> ${p.name}</label>
        `).join('');
    }

    async sendCompare() {
        const text = document.getElementById('compare-input').value.trim();
        if (!text) return;
        const ids = Array.from(document.querySelectorAll('.compare-checkbox:checked')).map(cb => cb.value);
        if (ids.length < 2) { this.showPopup('Ошибка', 'Выберите минимум 2 провайдера'); return; }

        const resultsDiv = document.getElementById('compare-results');
        resultsDiv.innerHTML = '<div class="typing"><div class="typing-dot"></div><div class="typing-dot"></div><div class="typing-dot"></div></div>';
        try {
            const data = await this.api('/api/chat/compare', {
                method: 'POST',
                body: JSON.stringify({ message: text, provider_ids: ids })
            });
            resultsDiv.innerHTML = Object.entries(data.responses || {}).map(([name, text]) => `
                <div class="compare-result-item"><h4>${name}</h4><p>${this.formatMessage(text)}</p></div>
            `).join('');
        } catch (e) {
            resultsDiv.innerHTML = '<p style="color:#ff3b30;">Ошибка: ' + e.message + '</p>';
        }
    }

    // ─── Multimodal ────────────────────────────────────

    setMultimodalMode(mode) {
        this.multimodalMode = mode;
        document.querySelectorAll('.mode-tab').forEach(t => t.classList.remove('active'));
        event.target.classList.add('active');
        this.selectedFile = null;
        document.getElementById('file-name').textContent = 'Нажмите для загрузки файла';
    }

    handleFile(input) {
        if (input.files && input.files[0]) {
            this.selectedFile = input.files[0];
            document.getElementById('file-name').textContent = this.selectedFile.name;
        }
    }

    async processMultimodal() {
        if (!this.selectedFile) { this.showPopup('Ошибка', 'Выберите файл'); return; }
        const fd = new FormData();
        fd.append('file', this.selectedFile);
        fd.append('mode', this.multimodalMode);
        fd.append('prompt', document.getElementById('multimodal-prompt').value);

        document.getElementById('multimodal-result').innerHTML = 'Обработка...';
        try {
            const resp = await fetch(`${API_BASE_URL}/api/multimodal`, {
                method: 'POST',
                headers: { 'Authorization': `Bearer ${this.token}` },
                body: fd
            });
            const data = await resp.json();
            document.getElementById('multimodal-result').textContent = data.result || 'Готово';
        } catch (e) {
            document.getElementById('multimodal-result').textContent = 'Ошибка: ' + e.message;
        }
    }

    // ─── Groups ────────────────────────────────────────

    async loadGroupMessages() {
        const list = document.getElementById('group-list');
        list.innerHTML = '<div style="text-align:center;padding:40px;color:var(--tg-theme-hint-color)">Загрузка...</div>';

        try {
            const data = await this.api('/api/groups/list');
            const groups = data.groups || [];
            if (groups.length === 0) {
                list.innerHTML = '<div style="text-align:center;padding:40px;color:var(--tg-theme-hint-color)">Нет групповых чатов. Напишите боту в группе Telegram.</div>';
                this.groupChatId = null;
                return;
            }
            this.groupChatId = groups[0];
            await this._fetchGroupMessages();
        } catch (e) {
            list.innerHTML = '<div style="text-align:center;padding:40px;color:var(--tg-theme-hint-color)">Групповой чат доступен только в Telegram</div>';
        }
    }

    async _fetchGroupMessages() {
        const list = document.getElementById('group-list');
        try {
            const data = await this.api(`/api/groups/messages?chat_id=${this.groupChatId}`);
            list.innerHTML = (data.messages || []).map(m => {
                const initial = (m.role === 'user' ? 'U' : 'B');
                const author = m.role === 'user' ? 'Вы' : 'Bot';
                return `
                    <div class="group-message">
                        <div class="group-avatar" style="background:${m.role === 'user' ? 'var(--blue)' : 'var(--purple)'}">${initial}</div>
                        <div class="group-message-content">
                            <div class="group-message-author">${author}</div>
                            <div class="group-message-text">${this.formatMessage(m.content)}</div>
                        </div>
                    </div>
                `;
            }).join('') || '<div style="text-align:center;padding:40px;color:var(--tg-theme-hint-color)">Нет сообщений</div>';
            list.scrollTop = list.scrollHeight;
        } catch (e) {
            list.innerHTML = '<div style="text-align:center;padding:20px;color:#ff3b30;">Ошибка загрузки: ' + e.message + '</div>';
        }
    }

    async sendGroupMessage() {
        const input = document.getElementById('group-input');
        const text = input.value.trim();
        if (!text) return;

        if (!this.groupChatId) {
            this.showPopup('Ошибка', 'Нет активного группового чата');
            return;
        }

        const list = document.getElementById('group-list');
        const initial = (this.user?.first_name?.[0] || 'U').toUpperCase();
        list.innerHTML += `
            <div class="group-message">
                <div class="group-avatar">${initial}</div>
                <div class="group-message-content">
                    <div class="group-message-author">${this.user?.first_name || 'Вы'}</div>
                    <div class="group-message-text">${text}</div>
                </div>
            </div>
        `;
        list.scrollTop = list.scrollHeight;
        input.value = '';

        try {
            const data = await this.api('/api/groups/messages', {
                method: 'POST',
                body: JSON.stringify({ text, chat_id: this.groupChatId })
            });
            if (data.response) {
                list.innerHTML += `
                    <div class="group-message">
                        <div class="group-avatar" style="background:var(--purple)">B</div>
                        <div class="group-message-content">
                            <div class="group-message-author">${data.provider_name || 'Bot'}</div>
                            <div class="group-message-text">${this.formatMessage(data.response)}</div>
                        </div>
                    </div>
                `;
                list.scrollTop = list.scrollHeight;
            }
        } catch (e) {
            list.innerHTML += `
                <div class="group-message">
                    <div class="group-avatar" style="background:var(--red)">!</div>
                    <div class="group-message-content">
                        <div class="group-message-author">Ошибка</div>
                        <div class="group-message-text">${e.message}</div>
                    </div>
                </div>
            `;
        }
    }

    // ─── Vibe Coding ───────────────────────────────────

    async loadProjects() {
        this.renderProjects();
    }

    renderProjects() {
        const container = document.getElementById('vibe-projects');
        if (!container) return;

        this.api('/api/vibe/projects').then(data => {
            this.projects = data.projects || [];
            container.innerHTML = this.projects.map(p => `
                <div class="project-item ${this.activeProject?.id === p.id ? 'active' : ''}" onclick="app.openProject(${p.id})">
                    <div class="project-info">
                        <strong>${p.name}</strong>
                        <span>${p.file_count || 0} файлов</span>
                    </div>
                    <button class="delete" onclick="event.stopPropagation(); app.deleteProject(${p.id})" title="Удалить">🗑</button>
                </div>
            `).join('');

            if (this.projects.length === 0) {
                container.innerHTML = '<div style="text-align:center;padding:20px;color:var(--tg-theme-hint-color)">Нет проектов. Создайте новый.</div>';
            }
        }).catch(() => {
            container.innerHTML = '<div style="text-align:center;padding:20px;color:var(--tg-theme-hint-color)">Ошибка загрузки проектов</div>';
        });
    }

    showCreateProject() {
        const name = prompt('Название проекта:');
        if (!name || !name.trim()) return;
        const desc = prompt('Описание (необязательно):') || '';

        this.api('/api/vibe/projects', {
            method: 'POST',
            body: JSON.stringify({ name: name.trim(), description: desc })
        }).then(() => {
            this.renderProjects();
            this.showPopup('Готово', 'Проект создан!');
        }).catch(e => {
            this.showPopup('Ошибка', e.message);
        });
    }

    async openProject(id) {
        try {
            const data = await this.api(`/api/vibe/projects/${id}`);
            this.activeProject = data;
            this.renderProjects();

            const terminal = document.getElementById('vibe-terminal');
            terminal.innerHTML = `<div class="terminal-line output">📁 Проект: ${data.name}</div>`;
            if (data.files && data.files.length > 0) {
                terminal.innerHTML += `<div class="terminal-line output">Файлы:\n${data.files.join('\n')}</div>`;
            } else {
                terminal.innerHTML += `<div class="terminal-line output">Проект пуст. Используйте терминал.</div>`;
            }
        } catch (e) {
            this.showPopup('Ошибка', 'Не удалось открыть проект');
        }
    }

    async deleteProject(id) {
        if (!confirm('Удалить проект?')) return;
        try {
            await this.api(`/api/vibe/projects/${id}`, { method: 'DELETE' });
            if (this.activeProject?.id === id) {
                this.activeProject = null;
                document.getElementById('vibe-terminal').innerHTML = '';
            }
            this.renderProjects();
        } catch (e) {
            this.showPopup('Ошибка', 'Не удалось удалить проект');
        }
    }

    async executeVibe() {
        const input = document.getElementById('vibe-input');
        const command = input.value.trim();
        if (!command) return;
        const terminal = document.getElementById('vibe-terminal');
        terminal.innerHTML += `<div class="terminal-line command">$ ${command}</div>`;
        input.value = '';
        try {
            const data = await this.api('/api/vibe/execute', {
                method: 'POST',
                body: JSON.stringify({ command })
            });
            terminal.innerHTML += `<div class="terminal-line output">${data.output || 'Выполнено'}</div>`;
            if (data.files) {
                terminal.innerHTML += `<div class="terminal-line output" style="color:var(--teal)">📁 Файлы:\n${data.files}</div>`;
            }
        } catch (e) {
            terminal.innerHTML += `<div class="terminal-line error">Ошибка: ${e.message}</div>`;
        }
        terminal.scrollTop = terminal.scrollHeight;
    }
}

const app = new ZIsxodApp();
window.app = app;
