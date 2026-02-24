/* static/js/alert.js */

document.addEventListener("DOMContentLoaded", () => {
    const form = document.getElementById("applicationForm");
    if (!form) return;

    const alertBox   = document.getElementById("fullScreenAlert");
    const closeBtn   = document.getElementById("closeAlertBtn");
    const submitBtn  = form.querySelector('[type="submit"]');

    // Bootstrap-модалка для помилок
    const errorModalEl   = document.getElementById("errorModal");
    const errorModalBody = document.getElementById("errorModalBody");
    const errorModal     = errorModalEl ? new bootstrap.Modal(errorModalEl) : null;

    // Закриття full-screen алерта
    if (closeBtn && alertBox) {
        closeBtn.addEventListener("click", () => {
            alertBox.classList.add("d-none");
        });
    }

    form.addEventListener("submit", async (e) => {
        e.preventDefault();
        
        // HTML5 + Bootstrap валідація
        if (!form.checkValidity()) {
            form.classList.add("was-validated");
            return;
        }

        const formData = new FormData(form);

        // UI: блокування кнопки і напис "Відправка..."
        if (submitBtn) {
            submitBtn.disabled = true;
            const originalText = submitBtn.innerHTML;
            submitBtn.dataset.originalText = originalText;
            submitBtn.innerHTML = 'Відправка…';
        }

        try {
            const response = await fetch(form.action, {
                method: form.method || "POST",
                body: formData
            });

            // Пробуємо прочитати JSON навіть при 400/500
            let data = null;
            try {
                data = await response.json();
            } catch {
                data = null;
            }

        if (!response.ok) {
            const msg =
                data?.message ||
                `HTTP помилка: ${response.status} ${response.statusText}`;
            showError(msg, data?.details);
            return;
        }

        if (data && data.status === "success") {
            form.reset();
            form.classList.remove("was-validated");
            educationIndex = 0;
            document.getElementById("educationContainer").innerHTML = "";
            document.getElementById("addEducationBtn").click();

            if (alertBox) {
                alertBox.classList.remove("d-none");
            }
            setTimeout(() => window.location.reload(), 500);
        } else {
            const msg =
                data?.message || "Сервер повернув невідомий формат відповіді.";
            showError(msg, data?.details);
        }
        } catch (err) {
            console.error("Помилка мережі або fetch:", err);
            showError("Не вдалося надіслати заявку. Перевірте з'єднання з інтернетом.");
        } finally {
            // Повертаємо кнопку до нормального стану
            if (submitBtn) {
                submitBtn.disabled = false;
                if (submitBtn.dataset.originalText) {
                    submitBtn.innerHTML = submitBtn.dataset.originalText;
                }
            }
        }
    });

    // Функція показу помилок
    function showError(message, details) {
        if (!errorModal || !errorModalBody) {
            // fallback, якщо раптом нема модалки
            alert(message);
            console.error("Details:", details);
            return;
        }

        let html = `<p>${message}</p>`;
        if (Array.isArray(details) && details.length > 0) {
            html += "<ul class='mb-0 small text-muted'>";
            for (const err of details) {
                const loc = Array.isArray(err.loc) ? err.loc.join(" → ") : err.loc;
                html += `<li><strong>${loc}</strong>: ${err.msg || err.message || "Помилка"}</li>`;
            }
            html += "</ul>";
        }

        errorModalBody.innerHTML = html;
        errorModal.show();
    }
});
