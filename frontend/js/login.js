// Переключение видимости пароля
const password = document.getElementById('password');
const eyeButton = document.querySelector('.auth-eye');
const eyeIcon = eyeButton.querySelector('img');

eyeButton.addEventListener('click', () => {
    const showPassword = password.type === 'password';

    password.type = showPassword ? 'text' : 'password';

    eyeIcon.src = showPassword
        ? 'assets/icons/auth-eye-off.svg'
        : 'assets/icons/auth-eye.svg';

    eyeButton.setAttribute('aria-label', showPassword
        ? 'Скрыть пароль'
        : 'Показать пароль');
});