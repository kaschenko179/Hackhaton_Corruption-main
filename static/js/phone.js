/* Налаштування для телефона */

document.getElementById("phone").addEventListener("input", function () {
    let value = this.value.replace(/\D/g, ""); // лишає тільки цифри

    // Автоматично додаємо 380
    if (!value.startsWith("380")) {
        value = "380" + value;  
    }
    // Додаємо +
    value = "+" + value;

    // Обрізаємо довжину до +380XXXXXXXXX (13 символів)
    value = value.slice(0, 13);

    this.value = value;
});