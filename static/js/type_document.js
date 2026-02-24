/* Налаштування документів*/

const docType = document.getElementById("docType");
const passportRow = document.getElementById("passportRow");
const seriesCol = document.getElementById("seriesCol");
const numberCol = document.getElementById("numberCol");
const passportNumber = document.getElementById("passportNumber");
const passportNumberError = document.getElementById("passportNumberError");

docType.addEventListener("change", () => {
    const type = docType.value;

    // ховаємо все
    passportRow.style.display = "none";
    seriesCol.style.display = "none";
    numberCol.style.display = "none";

    passportNumber.value = "";

    if (type === "book") {
        passportRow.style.display = "";     // показуємо рядок
        seriesCol.style.display = "";       // 4 колонки
        numberCol.style.display = "";       // 8 колонок
        passportNumber.placeholder = "6 цифр";
        passportNumberError.textContent = "Номер паспорта-книжечки має містити 6 цифр.";
    }

    if (type === "idcard") {
        passportRow.style.display = "";     // рядок показується
        seriesCol.style.display = "none";   // серія ховається
        numberCol.style.display = "";       // номер залишається
        passportNumber.placeholder = "9 цифр";
        passportNumberError.textContent = "Номер ID-картки має містити 9 цифр.";
    }
});


passportSeries.addEventListener("input", () => {
    // автоматичний верхній регістр
    passportSeries.value = passportSeries.value.toUpperCase();

    // залишає лише букви (А-Я, A-Z)
    passportSeries.value = passportSeries.value.replace(/[^A-ZА-ЯІЇЄҐ]/g, "");

    // максимум 2 символи
    if (passportSeries.value.length > 2) {
        passportSeries.value = passportSeries.value.slice(0, 2);
    }
});


// тільки цифри для РНОКПП
document.getElementById("rnokpp").addEventListener("input", function () {
    this.value = this.value.replace(/\D/g, '').slice(0, 10);
});



passportNumber.addEventListener("input", () => {
    // тільки цифри
    passportNumber.value = passportNumber.value.replace(/\D/g, "");

    const type = docType.value;

    if (type === "book") {
        // максимум 6 цифр
        if (passportNumber.value.length > 6) {
            passportNumber.value = passportNumber.value.slice(0, 6);
        }
    }

    if (type === "idcard") {
        // максимум 9 цифр
        if (passportNumber.value.length > 9) {
            passportNumber.value = passportNumber.value.slice(0, 9);
        }
    }
});
