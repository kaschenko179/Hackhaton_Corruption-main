/* Налаштування Освіти */

let educationIndex = 0; // Початковий індекс

function formatSpecialtyValue(raw) {
    let digits = raw.replace(/[^0-9]/g, "").slice(0, 7);
    if (digits.length === 0) {
        return "";
    }
    const first = digits.charAt(0);
    const rest = digits.slice(1).padEnd(6, "");
    return rest ? `${first}.${rest}` : `${first}.`;
}

function attachSpecialtyMask(input) {
    if (!input || input.dataset.maskAttached) return;
    input.dataset.maskAttached = "true";
    input.addEventListener("input", () => {
        input.value = formatSpecialtyValue(input.value);
    });
}

// Функція для перенумерації всіх блоків освіти
function renumberEducationBlocks() {
    // 1. Отримуємо всі блоки
    const container = document.getElementById("educationContainer");
    const blocks = container.querySelectorAll(".card[data-id]");

    // 2. Ітеруємо та оновлюємо
    blocks.forEach((block, newIndex) => {
        const index = newIndex + 1; // Новий індекс (починаючи з 1)

        // Оновлюємо відображуваний заголовок
        block.querySelector("h6").textContent = `Освіта №${index}`;

        // Оновлюємо data-id блоку (якщо потрібно)
        block.setAttribute("data-id", index);

        // Оновлюємо атрибут 'name' для всіх інпутів
        const inputs = block.querySelectorAll("input");
        inputs.forEach(input => {
            const currentName = input.getAttribute("name");
            
            // Регулярний вираз замінює старий індекс на новий
            // наприклад, education[OLD_INDEX][...] на education[NEW_INDEX][...]
            const newName = currentName.replace(/education\[\d+\]/, `education[${index}]`);
            input.setAttribute("name", newName);
        });
    });

    // 3. Оновлюємо глобальний індекс для наступного додавання
    // Це забезпечує, що новий блок матиме наступний порядковий номер.
    educationIndex = blocks.length;
}


document.getElementById("addEducationBtn").addEventListener("click", function () {
    educationIndex++;

    const block = document.createElement("div");
    block.classList.add("card", "p-3", "mb-2");
    block.style.border = "1px solid #d1d5db";
    block.style.borderRadius = "10px";
    block.setAttribute("data-id", educationIndex); // Використовуємо educationIndex для унікального ID на момент створення

    block.innerHTML = `
        <div class="d-flex justify-content-between align-items-center mb-2">
            <h6 class="m-0">Освіта №${educationIndex}</h6>
            <button type="button" class="btn btn-sm btn-danger remove-edu">Видалити</button>
        </div>

        <div class="row g-3">
            <div class="col-md-3">
                <label class="form-label">Серія *</label>
                <input type="text"
                       class="form-control"
                       name="education[${educationIndex}][series]"
                       pattern="([A-Za-z]?\\d{2}|\\d{2})"
                       placeholder="A12 aбо 12"
                       title="Серія: 1 літера та 2 цифри (наприклад, А12) або 2 цифри (наприклад, 12)."
                       maxlength="3"
                       required>
            </div>

            <div class="col-md-3">
                <label class="form-label">Номер *</label>
                <input type="text"
                       class="form-control"
                       name="education[${educationIndex}][number]"
                       pattern="\\d{6}"
                       placeholder = "123456"
                       title="Номер: завжди 6 цифр (наприклад, 123456)."
                       maxlength="6"
                       required>
            </div>

            <div class="col-md-3">
                <label class="form-label">Дата видачі *</label>
                <input type="date"
                       class="form-control"
                       name="education[${educationIndex}][date_issued]"
                       required>
            </div>

            <div class="col-md-3">
                <label class="form-label">Код спеціальності *</label>
                <input type="text"
                       class="form-control"
                       name="education[${educationIndex}][specialty_code]"
                       pattern="\\d{1}\\.\\d{6}"
                       placeholder="6.100000"
                       title="Код спеціальності: формат X.XXXXXX (наприклад, 6.160101)."
                       maxlength="8"
                       required>
                <div class="form-text">Після першої цифри крапка додається автоматично.</div>
            </div>

             <div class="col-md-12">
                <label class="form-label">Найменування спеціальності *</label>
                <input type="text"
                       class="form-control"
                       name="education[${educationIndex}][specialty_name]"
                       required>
            </div>
        </div>
    `;

    document.getElementById("educationContainer").appendChild(block);

    block.querySelector(".remove-edu").addEventListener("click", () => {
        block.remove();
        renumberEducationBlocks(); 
    });

    block.querySelectorAll('input[name$="[specialty_code]"]').forEach(attachSpecialtyMask);

    renumberEducationBlocks();
});

document.addEventListener("DOMContentLoaded", () => {
    const container = document.getElementById("educationContainer");
    document.querySelectorAll('input[name$="[specialty_code]"]').forEach(attachSpecialtyMask);

    if (container && container.children.length === 0) {
        document.getElementById("addEducationBtn").click();
    }

    container?.addEventListener("input", (event) => {
        if (event.target && event.target.matches('input[name$="[specialty_code]"]')) {
            event.target.value = formatSpecialtyValue(event.target.value);
        }
    });
});
