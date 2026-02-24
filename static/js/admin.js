document.addEventListener('DOMContentLoaded', function () {
    const searchInput  = document.getElementById('searchInput');
    const statusFilter = document.getElementById('statusFilter');
    const riskFilter   = document.getElementById('riskFilter');
    const table        = document.getElementById('candidatesTable');

    if (!table) return;

    const rows = table.querySelectorAll('tbody tr.candidate-row');

    // ---------- Фільтрація ----------
    function applyFilters() {
        const query     = (searchInput?.value || '').toLowerCase().trim();
        const statusVal = statusFilter?.value || '';
        const riskVal   = riskFilter?.value  || '';

        rows.forEach(row => {
            const text      = row.innerText.toLowerCase();
            const rowStatus = row.dataset.status || '';
            const rowRisk   = row.dataset.risk   || '';

            const matchesText   = !query     || text.includes(query);
            const matchesStatus = !statusVal || rowStatus === statusVal;
            const matchesRisk   = !riskVal   || rowRisk   === riskVal;

            const visible = matchesText && matchesStatus && matchesRisk;
            row.style.display = visible ? '' : 'none';

            const detailsId = row.dataset.detailsId;
            if (!visible && detailsId) {
                const detailsRow = document.getElementById(detailsId);
                if (detailsRow) {
                    detailsRow.classList.remove('show');
                }
            }
        });
    }

    if (searchInput)  searchInput.addEventListener('input',  applyFilters);
    if (statusFilter) statusFilter.addEventListener('change', applyFilters);
    if (riskFilter)   riskFilter.addEventListener('change',  applyFilters);

    // ---------- Кнопка "Розглянути / Деталі" ----------
    document.addEventListener('click', function (e) {
        const btn = e.target.closest('button[data-role="review-btn"]');
        if (!btn) return;

        const row = btn.closest('tr.candidate-row');
        if (!row) return;

        const candidateId = row.dataset.findId;
        const statusCell  = row.querySelector('[data-field="status-badge"]');
        if (!statusCell) return;

        // Якщо вже не "Новий" – просто працюємо як кнопка "Деталі"
        if (!statusCell.textContent.includes('Новий')) {
            return; // Bootstrap сам відкриє / закриє collapse
        }

        // Якщо "Новий" – одноразово шлемо запит на бекенд
        fetch(`/admin/candidate/${candidateId}/mark_in_review`, {
            method: 'POST',
            headers: {
                'X-Requested-With': 'XMLHttpRequest'
            }
        })
        .then(r => {
            if (!r.ok) throw new Error('Помилка відповіді серверу');
            return r.json();
        })
        .then(data => {
            if (data.status === 'ok') {
                // оновлюємо бейдж
                statusCell.innerHTML =
                    '<span class="badge text-bg-warning text-dark">На розгляді</span>';
                // міняємо текст кнопки
                btn.textContent = 'Деталі';
                // оновлюємо data-status, щоб фільтр по статусу працював
                row.dataset.status = 'in_review';
            } else {
                console.error('Помилка оновлення статусу:', data);
            }
        })
        .catch(err => {
            console.error('Fetch error:', err);
        });

        // ВАЖЛИВО: не робимо preventDefault().
        // Collapse від Bootstrap відпрацює миттєво, без очікування відповіді.
    });

    // ---------- Копіювання ID ----------
    document.addEventListener('click', function (e) {
        const btn = e.target.closest('button[data-role="copy-id"]');
        if (!btn) return;

        const id = btn.dataset.id;
        if (!id) return;

        if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(id).catch(() => {
                window.prompt('Скопіюйте ID вручну:', id);
            });
        } else {
            window.prompt('Скопіюйте ID вручну:', id);
        }
    });

    // ---------- AI резюме кандидата ----------
    document.addEventListener('click', function (e) {
        const btn = e.target.closest('button[data-role="ai-summary-btn"]');
        if (!btn) return;

        const detailsRow = btn.closest('tr.details-row');
        if (!detailsRow) return;

        const candidateId = detailsRow.dataset.findId;
        const statusEl = detailsRow.querySelector('[data-role="ai-summary-status"]');
        const outputEl = detailsRow.querySelector('[data-role="ai-summary-output"]');

        if (!candidateId || !outputEl) return;

        if (outputEl.dataset.loaded === 'true' || (outputEl.textContent || '').trim()) {
            return;
        }

        btn.disabled = true;
        if (statusEl) statusEl.textContent = 'Генерую короткий опис...';

        fetch(`/admin/candidate/${candidateId}/ai_summary`, {
            method: 'POST',
            headers: {
                'X-Requested-With': 'XMLHttpRequest'
            }
        })
        .then(r => {
            if (!r.ok) throw new Error('Помилка відповіді серверу');
            return r.json();
        })
        .then(data => {
            if (data.status === 'ok' && data.summary) {
                outputEl.textContent = data.summary;
                outputEl.dataset.loaded = 'true';
                if (statusEl) statusEl.textContent = 'Згенеровано.';
                btn.textContent = 'Готово';
            } else {
                if (statusEl) statusEl.textContent = 'Не вдалося згенерувати.';
            }
        })
        .catch(err => {
            console.error('Fetch error:', err);
            if (statusEl) statusEl.textContent = 'Помилка запиту до LLM.';
        })
        .finally(() => {
            btn.disabled = false;
        });
    });
});
