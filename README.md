<picture>
  <source media="(prefers-color-scheme: light)" srcset="frontend/public/valley.png">
  <img src="frontend/public/aurora.webp" width="100%" alt="Дом на берегу озера в долине Chank 4">
</picture>

<h1 align="center"><img src="frontend/public/logo.svg" height="30" alt=""> Chank 4</h1>

<p align="center">
  <strong>Minecraft Java Edition 26.3</strong> · Приватное&nbsp;выживание · До&nbsp;10&nbsp;игроков
</p>

<p align="center">
  <a href="#панель-управления"><strong>Панель</strong></a> ·
  <a href="docs/panel.md">Руководство</a> ·
  <a href="docs/server.md">Установка&nbsp;и&nbsp;копии</a> ·
  <a href="docs/development.md">Разработка</a>
</p>

## Первый вход

1. **Передай администратору ник** с учётом регистра. Код приглашения действует 24 часа.
2. **Добавь сервер** по адресу из приглашения. Подойдёт обычный клиент без модов.
3. **Введи код и придумай пароль** из 8–64 знаков. При следующих входах нужен только пароль.

Если мир спит, первое подключение его разбудит. При тайм-ауте зайди ещё раз.

> **Используй отдельный игровой пароль.** Код и пароль видны на экране и передаются без шифрования.

<details>
<summary><strong>Как включить голосовой чат</strong></summary>

1. Установи [Fabric Loader для Java 26.3](https://fabricmc.net/use/installer/).
2. Скачай [Simple Voice Chat 2.6.28 для Fabric](https://modrinth.com/mod/simple-voice-chat/version/6mgv79ZZ) и положи JAR в папку `mods` выбранного профиля.
3. Запусти профиль Fabric, зайди в мир и нажми <kbd>V</kbd>. Выбери микрофон и режим разговора.

Обычный голос слышно на **32 блока**, шёпот — на **8**. На большом расстоянии создай группу. Встроенная запись отключена.

[Инструкция Simple Voice Chat](https://modrepo.de/minecraft/voicechat/wiki/installation)

</details>

<details>
<summary><strong>Команды и клавиши в игре</strong></summary>

| Ввод | Что произойдёт |
| --- | --- |
| <kbd>Tab</kbd> | Откроется список игроков с пингом, измерением и TPS |
| `/chank` | Откроется меню с личной статистикой и подсказками по плагинам |
| `/atlas` | Выбери общую метку в чате. Стрелка укажет путь в Верхнем мире |
| `/atlas stop` | Указатель исчезнет |
| `/sit` · `/lay` · `/crawl` | Сесть, лечь или ползти, если включён [GSit](https://modrinth.com/plugin/gsit) |

Чтобы сесть на ступеньку, нажми на неё пустой рукой. Чтобы встать, нажми <kbd>Shift</kbd>. Лежание не засчитывается как сон.

</details>

## Панель управления

На сервере открой [локальную панель](http://127.0.0.1:8414/). Для доступа с других устройств выбери [домашнюю сеть или HTTPS](docs/server.md#сеть). Нажми на адрес игры в шапке и отправь его другу вместе с кодом.

[Приглашения](docs/panel.md#приглашения) · [Консоль](docs/panel.md#консоль) · [Копии мира](docs/server.md#резервные-копии)

| [Карта мира](docs/panel.md#карта-мира) | [Правила игры](docs/panel.md#правила-игры) |
| :---: | :---: |
| [![Карта в 3D с метками дома, рудника и портала](docs/map.webp)](docs/map.webp) | [![Редактор правил Верхнего мира](docs/world.png)](docs/world.png) |
| Личные метки и маршруты через `/atlas` | 58 правил для трёх измерений |

**Быстрый поиск** · <kbd>Ctrl</kbd> + <kbd>K</kbd> открывает список разделов.

**[Автодополнение](docs/panel.md#консоль)** · Набери `gamerule инв` в консоли и нажми <kbd>Tab</kbd> — появится `gamerule keep_inventory`.
