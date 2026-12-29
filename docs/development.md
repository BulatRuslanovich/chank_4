[← Chank 4](../README.md) · [Панель](panel.md) · [Сервер](server.md) · **Разработка**

# Устройство проекта

Один контейнер обслуживает веб-панель, вход в игру и голос. Python остаётся запущенным, когда мир спит. RCON выключен. Панели не нужен доступ к Docker API или общему Caddy.

## Где искать код

| Часть проекта | Точка входа |
| --- | --- |
| Веб-панель | [Макет](../frontend/app/layout.tsx) · [Компоненты](../frontend/components/) · [Клиент API](../frontend/lib/api.ts) |
| HTTP и управление Paper | [Запросы и сессии](../panel/main.py) · [Жизненный цикл](../panel/game.py) · [Архивы](../panel/worldzip.py) |
| Обслуживание | [Таймер и предупреждения](../panel/maintenance.py) · [Планирование в панели](../frontend/components/maintenance.tsx) · [Поиск и очистка копий](../frontend/lib/backups.ts) |
| Доступ | [Игровой прокси](../panel/proxy.py) · [Белый список](../panel/store.py) · [Домашняя сеть](../panel/lan.py) · [Голос](../panel/voice.py) |
| Плагин Chank 1.4 | [Вход и телеметрия](../plugin/src/main/java/ru/chank/Chank.java) · [Оформление](../plugin/src/main/java/ru/chank/Style.java) · [Статистика](../plugin/src/main/java/ru/chank/Records.java) |
| Правила мира | [Каталог правил](../panel/rulebook.py) · [Чтение и применение](../panel/rules.py) · [Данные Paper](../plugin/src/main/java/ru/chank/WorldRules.java) |
| Подсказки | [Каталог Paper](../plugin/src/main/java/ru/chank/CommandCatalog.java) · [Подбор вариантов](../frontend/lib/completion.ts) · [Строка ввода](../frontend/components/command-line.tsx) |
| Карта | [Сбор рельефа](../plugin/src/main/java/ru/chank/Atlas.java) · [Хранение](../panel/atlas.py) · [Отображение](../frontend/components/map.tsx) |

### Как проходит подключение

- **Игра.** Прокси проверяет ник до запуска Java. Paper слушает `127.0.0.1:25566` внутри контейнера. Плагин проверяет код и пароль до появления игрока в мире. При потере связи с плагином прокси прекращает принимать подключения.
- **Голос.** У локального интерфейса и домашней сети отдельные входы UDP. Пакеты попадают на `127.0.0.1:24454` внутри контейнера только при активном Simple Voice Chat. Голосовой трафик не будит Paper.
- **Панель.** Python отдаёт API и статические файлы из `frontend/out` на одном порту. [assets.py](../panel/assets.py) собирает маршруты и хеши встроенных скриптов для Content Security Policy.

## Данные карты

Chank снимает поверхность уже загруженных чанков с шагом в четыре блока. Цвета и высота схематичны, подземные постройки скрыты. В 3D точки привязаны к образцам поверхности. Для точных координат используй вид 2D или поля ввода.

- Карта и метки хранятся в `state/game/world/chank4/atlas.json`. Если число чанков превышает 12 000, остаются 10 000 последних добавленных.
- Браузер повторно загружает рельеф только после изменения версии карты.
- При миграции с `state/map.json` панель читает высоты из сохранённых регионов 26.3 и переименовывает старый файл в `state/map.legacy.json`. Там, где высот ещё нет, участок остаётся плоским до обновления плагином.

Статистика игроков хранится рядом с картой в `world/chank4`. Плагин сохраняет её примерно каждые 10 секунд и при выходе игрока. Оба вида данных входят в [копию мира](server.md#резервные-копии).

## Сборка

[Dockerfile](../Dockerfile) собирает интерфейс и плагин в отдельных этапах. [Контекст сборки](../.dockerignore) исключает каталог `state/` и файл `.env`.

| Этап | Что входит |
| --- | --- |
| Веб · Node.js 24 | Next.js 16 с App Router, React 19, TypeScript, TanStack Query, Lucide и локальные шрифты. Выполняются `npm ci`, `npm test` и `npm run build` |
| Плагин · Java 25 | Maven собирает [Chank](../plugin/pom.xml) для Paper 26.3 |
| Сервер | При чистой сборке [fetch.py](../fetch.py) выбирает последнюю стабильную сборку Paper для зафиксированной версии игры и совместимый релиз SkinsRestorer. Загрузки проверяются по контрольным суммам |
| Плагины | [addons.json](../panel/addons.json) фиксирует версии и SHA-512 Simple Voice Chat и GSit. [bundle.py](../bundle.py) проверяет файлы. Начальные настройки копируются только для отсутствующих файлов |
| Проверки Python | На время тестов подключается каталог [tests/](../tests/). В итоговый контейнер он не копируется |

## Локальные проверки

Из корня проекта запусти тесты Python.

```bash
PYTHONPATH=panel python3 \
  -m unittest discover \
  -s tests -v
```

Для интерфейса используй Node.js 24. Полноценный вход в панель требует доступного API на том же источнике.

```bash
cd frontend
npm ci
npm test
npm run build
npm run check
```

Для сборки без перезапуска выполни `docker compose build` из корня проекта. Перед применением образа проверь онлайн. Команда `docker compose up -d --build --wait` пересоздаст контейнер при изменении образа. На основном хосте есть [обновление с резервной копией](server.md#команды-хоста).

## Оформление

[Палитры и шрифты](../frontend/app/appearance.css) задают цвета для всех разделов. [Меню оформления](../frontend/components/appearance.tsx) хранит выбор в `localStorage` по ключу `chank.appearance`. Если запись недоступна, настройки действуют до перезагрузки. Onest, Inter и JetBrains Mono входят в сборку панели.

[Пейзаж](../frontend/lib/appearance.ts) зависит от времени в Верхнем мире. На экране входа и без игровых часов он соответствует выбранной палитре.

[Закат](../frontend/public/dusk.webp) · [Иней](../frontend/public/frost.webp) · [Тайга](../frontend/public/glade.webp) · [Запросы для встроенного ImageGen](dusk-prompt.txt)

[Логотип](../frontend/public/logo.svg) · [Значки обзора](../frontend/public/inventory.svg) · [Лагерь](../frontend/public/island.svg)

Обложка README меняется в зависимости от темы просмотра. [Долина](../frontend/public/valley.png) · [Северное сияние](../frontend/public/aurora.webp) · [Запрос для ImageGen](aurora-prompt.txt)
