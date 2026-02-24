/* Автоматичне збільшення ВСІХ textarea */

document.querySelectorAll('textarea').forEach(textarea => {
    textarea.style.overflow = 'hidden';
    textarea.style.resize = 'none';

    const autoResize = () => {
        textarea.style.height = 'auto';
        textarea.style.height = textarea.scrollHeight + 'px';
    };

    textarea.addEventListener('input', autoResize);
    autoResize();
});

