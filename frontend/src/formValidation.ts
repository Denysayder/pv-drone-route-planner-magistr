// Native validation text follows the app language even in an English-language browser.
export function installUkrainianValidation() {
  const isField = (target: EventTarget | null): target is HTMLInputElement | HTMLSelectElement | HTMLTextAreaElement =>
    target instanceof HTMLInputElement || target instanceof HTMLSelectElement || target instanceof HTMLTextAreaElement;
  document.addEventListener('invalid', event => {
    const field = event.target;
    if (!isField(field)) return;
    field.setCustomValidity('');
    const validity = field.validity;
    let message = 'Перевірте значення цього поля.';
    if (validity.valueMissing) message = field instanceof HTMLSelectElement ? 'Виберіть значення.' : 'Заповніть це поле.';
    else if (validity.typeMismatch) message = field instanceof HTMLInputElement && field.type === 'email' ? 'Введіть коректну електронну адресу.' : 'Введіть коректне значення.';
    else if (validity.tooShort && field instanceof HTMLInputElement) message = `Введіть щонайменше ${field.minLength} символів.`;
    else if (validity.tooLong && field instanceof HTMLInputElement) message = `Введіть щонайбільше ${field.maxLength} символів.`;
    else if (validity.rangeUnderflow && field instanceof HTMLInputElement) message = `Мінімальне значення: ${field.min}.`;
    else if (validity.rangeOverflow && field instanceof HTMLInputElement) message = `Максимальне значення: ${field.max}.`;
    else if (validity.stepMismatch) message = 'Введіть значення з допустимим кроком.';
    field.setCustomValidity(message);
  }, true);
  for (const name of ['input', 'change']) document.addEventListener(name, event => {
    if (isField(event.target)) event.target.setCustomValidity('');
  }, true);
}
