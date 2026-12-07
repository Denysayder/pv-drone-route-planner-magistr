// The application has one interface language. Protocol codes and user text stay intact.
const catalog: Record<string, string> = {
  'PV Thermography Survey 4K - Yearly 1': 'Термографічне обстеження СЕС 4K — щорічне, 1',
  'PV Thermography Survey': 'Термографічне обстеження СЕС',
  '4K Yearly 1': '4K Щорічне, 1',
  'Generic DJI M3T': 'Типовий DJI M3T',
  'DJI Mavic 3T — Thermal': 'DJI Mavic 3T — тепловізійне знімання',
  'Synthetic training site (CH) — not Dogger': 'Синтетична навчальна станція (Швейцарія)',
  'Synthetic training drone v1 (preview only)': 'Синтетичний навчальний дрон v1 (лише перегляд)',
  'Synthetic survey test profile v1': 'Синтетичний тестовий профіль знімання v1',
  'Training EB': 'Навчальна група оцінювання',
  'Training area': 'Навчальна ділянка',
  'Training takeoff': 'Навчальна точка зльоту',
};
export function displayName(value: string): string {
  return catalog[value] ?? value.replace(/^Flight campaign (\d+)$/, 'Польотна кампанія $1')
    .replace(/^Area_(\d+) \(Standard\)/, 'Ділянка_$1 (Стандартна)')
    .replace(/^Area (\d+)$/, 'Ділянка $1').replace(/^Takeoff (\d+)$/, 'Точка зльоту $1')
    .replace(/^NOFLY (\d+)$/, 'Заборонена зона $1').replace(/^EB (\d+)$/, 'Група оцінювання $1')
    .replace(/ \(part (\d+(?:\/\d+)?)\)/g, ' (частина $1)');
}
const statuses: Record<string, string> = {
  ADMIN:'Адміністратор', OPERATOR:'Оператор', PENDING_DISPATCH:'Очікує надсилання',
  QUEUED:'У черзі', RUNNING:'Розраховується', READY:'Готово', SUCCEEDED:'Розрахунок завершено', FAILED:'Помилка розрахунку',
  BLOCKED:'Розрахунок заблоковано', INVALIDATED:'Потрібен перерахунок',
};
export const statusLabel = (code: string) => statuses[code] || 'Невідомий стан';
const actions: Record<string, string> = {
  camera_start:'Увімкнути знімання', camera_stop:'Вимкнути знімання',
  camera_capture:'Зробити знімок', takeoff:'Зліт', land:'Посадка',
  hover:'Зависання', yaw:'Поворот', climb:'Набір висоти', descend:'Зниження',
  stop_hover_yaw:'Зупинка, зависання та поворот', battery_swap:'Заміна акумулятора', vertical:'Вертикальний рух',
};
export const actionLabel = (code: string) => actions[code] || 'Дія маршруту';
const fields: Record<string,string> = {
  name:'Назва', email:'Електронна пошта', password:'Пароль', currentPassword:'Поточний пароль',
  newPassword:'Новий пароль', role:'Роль', isActive:'Активність', acquisition_date:'Дата знімання',
  package_ids:'Пакети послуг', drone_profile_id:'Дрон', start_date:'Дата початку',
  geometry:'Геометрія', flight_areas:'Ділянки польотів', exclusion_zones:'Заборонені зони',
  takeoffs:'Точки зльоту', evaluation_batches:'Групи оцінювання', selected_edge:'Напрямок польоту',
  settings:'Налаштування', timezone:'Часовий пояс', manual_windows:'Інтервали польотів',
  starts_at:'Початок', ends_at:'Кінець', non_field_errors:'Помилка перевірки',
  nominal_agl_m:'Висота над землею', survey_speed_mps:'Швидкість знімання',
  transit_speed_mps:'Швидкість перельоту', front_overlap:'Поздовжнє перекриття',
  side_overlap:'Поперечне перекриття', reserve_fraction:'Резерв акумулятора',
  battery_variant:'Варіант акумулятора', endurance_s:'Тривалість роботи', ground_model:'Модель поверхні',
};
export const fieldLabel = (key: string) => fields[key] || 'Поле';
