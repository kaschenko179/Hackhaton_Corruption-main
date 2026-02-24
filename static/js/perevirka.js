document.addEventListener("DOMContentLoaded", function () {
    const compareBtn = document.getElementById("compareModeBtn");
    const rows = document.querySelectorAll(".candidate-row");
    const modalBody = document.getElementById("compareModalBody");
    const statusFilter = document.getElementById("statusFilter");

    let compareMode = false;
    let selectedIds = [];
    let previousStatusFilterValue = statusFilter ? statusFilter.value : "";

    function showAlert(msg) {
        alert(msg);
    }

    function setModeOn() {
        compareMode = true;
        selectedIds = [];

        compareBtn.classList.remove("btn-outline-primary");
        compareBtn.classList.add("btn-primary");
        compareBtn.textContent = "Порівняти обраних";

        // запам'ятовуємо поточний фільтр статусу і фіксуємо "На розгляді"
        if (statusFilter) {
            previousStatusFilterValue = statusFilter.value;
            statusFilter.value = "in_review";
            statusFilter.disabled = true;
            statusFilter.dispatchEvent(new Event("change"));
        }

        // показуємо чекбокси тільки для in_review, іншим — ховаємо/блокуємо
        document.querySelectorAll(".candidate-row").forEach(row => {
            const status = row.dataset.status;
            const cell = row.querySelector(".candidate-select-cell");
            if (!cell) return;

            const idx = cell.querySelector(".row-index");
            const cb = cell.querySelector(".compare-checkbox");
            if (!idx || !cb) return;

            if (status === "in_review") {
                idx.classList.add("d-none");
                cb.checked = false;
                cb.disabled = false;
                cb.classList.remove("d-none");
            } else {
                idx.classList.remove("d-none");
                cb.checked = false;
                cb.disabled = true;
                cb.classList.add("d-none");
            }
        });
    }

    function setModeOff() {
        compareMode = false;
        selectedIds = [];

        compareBtn.classList.remove("btn-primary");
        compareBtn.classList.add("btn-outline-primary");
        compareBtn.textContent = "Порівняти";

        // повертаємо фільтр статусу як був до порівняння
        if (statusFilter) {
            statusFilter.disabled = false;
            statusFilter.value = previousStatusFilterValue || "";
            statusFilter.dispatchEvent(new Event("change"));
        }

        // ховаємо всі чекбокси, показуємо номери
        document.querySelectorAll(".candidate-select-cell").forEach(cell => {
            const idx = cell.querySelector(".row-index");
            const cb = cell.querySelector(".compare-checkbox");
            if (idx) idx.classList.remove("d-none");
            if (cb) {
                cb.checked = false;
                cb.disabled = false;
                cb.classList.add("d-none");
            }
        });
    }

    // клік по кнопці "Порівняти"
    compareBtn.addEventListener("click", function () {
        if (!compareMode) {
            setModeOn();
            showAlert("Оберіть двох кандидатів зі статусом «На розгляді».");
            return;
        }

        if (selectedIds.length !== 2) {
            showAlert("Потрібно обрати рівно 2 кандидатів зі статусом «На розгляді».");
            return;
        }

        const [id1, id2] = selectedIds;

        fetch("/api/candidates/compare", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ id1, id2 }),
        })
        .then(resp => {
            if (!resp.ok) throw new Error("Помилка запиту");
            return resp.json();
        })
        .then(data => {
            const text = data.comparison_text || "Результат порівняння відсутній.";

            const better = data.better_candidate || {};
            const worse = data.worse_candidate || {};
            const betterRisk = data.better_risk || {};
            const worseRisk = data.worse_risk || {};

            modalBody.innerHTML = `
                <p>${text}</p>

                <div class="row mt-3">
                  <div class="col-md-6">
                    <div class="card border-success mb-3">
                      <div class="card-header bg-success text-white">
                        Кращий кандидат
                      </div>
                      <div class="card-body">
                        <h5 class="card-title">${better.fullName || better.full_name || ""}</h5>
                        <p class="card-text mb-1"><strong>Посада:</strong> ${better.position || "—"}</p>
                        <p class="card-text mb-1"><strong>Рівень ризику:</strong> ${betterRisk.risk_level || "—"}</p>
                        <p class="card-text mb-1"><strong>Бал:</strong> ${betterRisk.final_score ?? "—"}</p>
                        <p class="card-text mb-1"><strong>Авто-рішення:</strong> ${betterRisk.auto_decision || "—"}</p>
                      </div>
                    </div>
                  </div>

                  <div class="col-md-6">
                    <div class="card border-danger mb-3">
                      <div class="card-header bg-danger text-white">
                        Гірший кандидат
                      </div>
                      <div class="card-body">
                        <h5 class="card-title">${worse.fullName || worse.full_name || ""}</h5>
                        <p class="card-text mb-1"><strong>Посада:</strong> ${worse.position || "—"}</p>
                        <p class="card-text mb-1"><strong>Рівень ризику:</strong> ${worseRisk.risk_level || "—"}</p>
                        <p class="card-text mb-1"><strong>Бал:</strong> ${worseRisk.final_score ?? "—"}</p>
                        <p class="card-text mb-1"><strong>Авто-рішення:</strong> ${worseRisk.auto_decision || "—"}</p>
                      </div>
                    </div>
                  </div>
                </div>
            `;

            const modal = new bootstrap.Modal(document.getElementById("compareModal"));
            modal.show();

            setModeOff();
        })
        .catch(err => {
            console.error(err);
            modalBody.innerHTML = `<div class="alert alert-danger">Не вдалося виконати порівняння.</div>`;
            const modal = new bootstrap.Modal(document.getElementById("compareModal"));
            modal.show();
            setModeOff();
        });
    });

    // клік по рядку / чекбоксу
    rows.forEach(row => {
        const checkbox = row.querySelector(".compare-checkbox");
        const id = row.dataset.candidateId;
        const status = row.dataset.status;

        if (!checkbox || !id) return;

        const isAllowed = status === "in_review";

        row.addEventListener("click", (e) => {
            if (!compareMode) return;
            if (!isAllowed) {
                showAlert("Порівнювати можна лише кандидатів зі статусом «На розгляді».");
                return;
            }
            if (e.target.tagName === "INPUT") return;

            checkbox.checked = !checkbox.checked;
            toggleSelected(id, checkbox.checked);
        });

        checkbox.addEventListener("click", (e) => {
            if (!compareMode) {
                e.preventDefault();
                return;
            }
            if (!isAllowed) {
                e.preventDefault();
                showAlert("Порівнювати можна лише кандидатів зі статусом «На розгляді».");
                return;
            }
            toggleSelected(id, checkbox.checked);
            e.stopPropagation();
        });
    });

    function toggleSelected(id, isChecked) {
        if (isChecked) {
            if (!selectedIds.includes(id)) {
                if (selectedIds.length >= 2) {
                    showAlert("Можна обрати не більше 2 кандидатів.");
                    const row = document.querySelector(`tr[data-candidate-id="${id}"]`);
                    const cb = row?.querySelector(".compare-checkbox");
                    if (cb) cb.checked = false;
                    return;
                }
                selectedIds.push(id);
            }
        } else {
            selectedIds = selectedIds.filter(x => x !== id);
        }
    }
});
