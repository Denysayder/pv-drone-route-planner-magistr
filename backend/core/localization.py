"""Ukrainian display labels for saved results; protocol data remains unchanged."""
import re

LEGACY_ASSUMPTIONS = {'Flat ground preview; AGL only, AMSL and ellipsoid unknown.': 'Модель рівної поверхні; лише висота над землею, абсолютна й еліпсоїдальна висоти невідомі.', 'AEQD metric projection; distance includes horizontal flight and vertical climb/descent.': 'Метрична проєкція AEQD; відстань ураховує горизонтальний політ, набір висоти та зниження.', 'Nearest takeoff: distance to survey polygon, UUID tie break; no fallback.': 'Найближча точка зльоту визначається за відстанню до полігона знімання; за однакової відстані — за UUID, без запасного варіанта.', 'Area order UUID; strips centered at equal spacing <= profile spacing; serpentine fragments.': 'Порядок ділянок — за UUID; смуги розташовано рівномірно з кроком не більшим за заданий у профілі; рух змійкою.', 'Stop at each waypoint; symmetric acceleration/deceleration, stationary yaw; no curved corner cutting.': 'Зупинка в кожній точці маршруту; симетричні розгін і гальмування, поворот на місці; без зрізання кутів.', 'Transit: survey buffer 50 m plus explicit transit polygons; NOFLY buffer 3 m + 0.05 m numerical clearance.': 'Переліт: буфер знімання 50 м та задані полігони перельоту; буфер заборонених зон 3 м і числовий запас 0,05 м.', 'Frozen Daily forecast windows; provider inputs are preserved in the campaign snapshot.': 'Зафіксовані інтервали щоденного прогнозу; вхідні дані сервісу збережено в знімку польотної кампанії.', 'Explicit manual windows in station time.': 'Явно задані ручні інтервали за часом станції.', 'Planning windows 09:00–17:00 station time for 14 days; not weather-derived.': 'Планові інтервали: 09:00–17:00 за часом станції протягом 14 днів; без урахування погоди.', 'Each complete survey polygon fits one drone/day/window; oversized polygons require explicit geometry splitting.': 'Знімання кожного полігона має вкладатися в один інтервал одного дня для одного дрона; великі полігони потрібно поділити вручну.', 'Camera coverage uses swept nadir footprint; tolerated uncovered fraction <=0.5%.': 'Покриття визначається за смугою знімання камери в надирі; допустима непокрита частка — до 0,5%.', 'Fresh battery set per route; hot/cold replacement gaps between routes are reserved in schedule, outside individual route duration.': 'Для кожного маршруту — заряджений комплект акумуляторів; час заміни між маршрутами враховано в розкладі окремо від тривалості маршруту.', 'Survey speed is limited by the camera minimum photo interval when specified.': 'Швидкість знімання обмежується мінімальним інтервалом між знімками камери, якщо його задано.', 'Published endurance is an ideal-condition bound; the selected reserve and duration are planning estimates, not measured battery state.': 'Заявлена тривалість роботи стосується ідеальних умов; вибрані резерв і тривалість є плановими оцінками, а не виміряним станом акумулятора.'}

def normalize_assumption(value):
    if re.fullmatch(r"Own heuristic, not [^;\n]+ solver; not globally optimal\.", value):
        return "Власний евристичний алгоритм; глобальна оптимальність не гарантується."
    return value


def assumption_label(value):
    value = normalize_assumption(value)
    return LEGACY_ASSUMPTIONS.get(value, value)

def display_name(value):
    value = re.sub(r"^Flight campaign (\d+)$", r"Польотна кампанія \1", value)
    value = re.sub(r"^Area (\d+)", r"Ділянка \1", value)
    return value.replace("Training area", "Навчальна ділянка").replace(" (part ", " (частина ")

def window_source_label(value):
    return {"manual": "Вручну", "weather_forecast_v1": "За щоденним прогнозом погоди", "planning_default_v1": "Типові планові інтервали", "training_manual_default_v1": "Типові навчальні інтервали"}.get(value, "Збережений інтервал")


LEGACY_PLANNER_MESSAGES = {
    "Manual windows must not overlap.": "Ручні інтервали не мають перетинатися.",
    "Edit or copy the campaign to calculate with the current planner version; saved results are unchanged.": "Відредагуйте або скопіюйте польотну кампанію для розрахунку поточною версією планувальника; збережені результати не змінюються.",
    "Choose a ground model in the flight settings; terrain is unknown.": "Виберіть модель поверхні в налаштуваннях польоту; рельєф невідомий.",
    "This planner requires versioned motion policy v1.": "Для планувальника потрібна політика руху версії v1.",
    "The selected drone has no supported camera specifications.": "Вибраний дрон не має підтримуваних характеристик камери.",
    "Overlaps must be between 0 and 0.95.": "Перекриття має бути в межах від 0 до 0,95.",
    "Place a takeoff.": "Додайте точку зльоту.",
    "The planner supports sites spanning at most 0.2° per axis.": "Планувальник підтримує ділянки розміром щонайбільше 0,2° за кожною віссю.",
    "Supply 1–100 manual windows.": "Задайте 1–100 ручних інтервалів.",
    "Explicit valid ": "Потрібно явно вказати коректне значення ",
    " required.": ".",
    "Simplify geometry: at most 600 navigation vertices.": "Спростіть геометрію: допускається щонайбільше 600 навігаційних вершин.",
    "Calculation limit reached; split the area.": "Досягнуто межі розрахунку; поділіть ділянку.",
    "Takeoff or route point is outside the permitted flight area. Draw a transit polygon connecting the takeoff to the survey area, or move the takeoff.": "Точка зльоту або маршруту поза дозволеною ділянкою польотів. Намалюйте полігон перельоту між точкою зльоту та ділянкою знімання або перемістіть точку зльоту.",
    "Nearest takeoff cannot reach all strips without crossing exclusions. Draw a connected transit area.": "З найближчої точки зльоту неможливо досягти всіх смуг без перетину заборонених зон. Намалюйте сполучену ділянку перельоту.",
    "More than 2000 strips; split the area.": "Понад 2000 смуг; поділіть ділянку.",
    "No survey strips remain.": "Не залишилося смуг знімання.",
    ": exclusions remove the whole survey area.": ": заборонені зони перекривають усю ділянку знімання.",
    ": select a direction edge.": ": виберіть ребро напрямку польоту.",
    ": uncovered fraction ": ": частка непокритої площі ",
    "; split or adjust the survey profile.": "; поділіть ділянку або змініть профіль знімання.",
    ": the complete polygon, safe returns, landings and swaps must fit one drone/day/window. Split the survey polygon into smaller areas or supply a longer window.": ": знімання всього полігона, безпечні повернення, посадки та заміни акумуляторів мають вкладатися в один інтервал одного дня для одного дрона. Поділіть полігон на менші ділянки або задайте довший інтервал.",
    "Each flight window must start and end on the same station-local date. Add a separate window for each day.": "Кожен інтервал польотів має починатися та завершуватися в межах одного дня за часом станції. Додайте окремий інтервал для кожного дня.",
    "The flight window end must be later than its start.": "Кінець інтервалу польотів має бути пізніше за початок.",
    "Flight windows cannot be earlier than the campaign start date.": "Інтервали польотів не можуть передувати даті початку кампанії.",
    "Use same-day station-local times with valid UTC offsets (including DST).": "Використовуйте час у межах одного дня за часовим поясом станції з коректним зміщенням від UTC (з урахуванням літнього часу).",
    "Survey segment leaves permitted space.": "Відрізок знімання виходить за межі дозволеного простору.",
    "A survey leg plus safe return exceeds usable endurance; split the area or choose another profile.": "Тривалість відрізка знімання з безпечним поверненням перевищує доступний час польоту; поділіть ділянку або виберіть інший профіль.",
    "Full path validation failed.": "Перевірка повного маршруту не пройдена."
}

def job_message(value):
    for source, label in sorted(LEGACY_PLANNER_MESSAGES.items(), key=lambda item: -len(item[0])):
        value = value.replace(source, label)
    return value
