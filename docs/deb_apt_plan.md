# Measure Twice: пакет .deb и репозиторий apt (0.1.5)

Решение заказчика 1056 (02.12): Linux .deb + apt, как у VATelse. Образец — VATelse
(`packaging/build_deb.sh`, `packaging/apt_index.py`, `packaging/publish_linux.sh`,
`docs/linux_deb_release_ru.md`); здесь то же устройство с именами Measure Twice.

## Что остаётся как было

- Архив `measure_twice-<версия>-linux-x86_64.tar.gz` выпускается по-прежнему и стоит в
  `latest.json` под ключом `linux-x86_64`: 0.1.4 берёт обновление только оттуда и ставит
  только `.tar.gz` (`measure_twice/update/manifest.py`, `install.py`). `.deb` в `latest.json`
  не пишется ни под каким ключом.
- Установки из архива обновляются из программы, как раньше.

## Пакет

- Имя пакета и команды: `measure-twice` (в именах Debian нет `_`). Файл
  `measure-twice_<версия>_amd64.deb`.
- Содержимое:
  - `/opt/measure-twice/` — папка сборки `dist/measure_twice` целиком, программа
    `/opt/measure-twice/measure_twice`;
  - `/opt/measure-twice/package.txt` (строка `deb`) — метка «ставит и обновляет менеджер
    пакетов»; её нет в архиве `.tar.gz`;
  - `/usr/bin/measure-twice` — ссылка на программу;
  - `/usr/share/applications/measure-twice.desktop` — пункт меню;
  - `/usr/share/icons/hicolor/scalable/apps/measure-twice.svg` — значок
    (`measure_twice/data/icon.svg`).
- `Depends`: системные библиотеки, которых PyInstaller не кладёт в сборку (список — по
  проверке собранной папки, см. `packaging/build_deb.py`).
- Данные пользователя (`~/.local/share/…`) в пакет не входят: удаление пакета их оставляет.
- Сборка: `packaging/build_deb.py <папка сборки> <версия> <папка вывода>`, через `dpkg-deb`
  (`--root-owner-group`, `xz`).

## Как программа узнаёт, что она из .deb

`measure_twice.update.install.installed_by_package(folder)`: есть `package.txt` в папке
программы. Тогда (как в VATelse):

- при запуске о новой версии не сообщается (о ней говорит система);
- «Проверить обновления» проверяет сайт как обычно, но при новой версии не скачивает её, а
  пишет: «Version X is available. Update it with your system updates or with:
  `sudo apt update && sudo apt upgrade`»;
- `install.install` для такой папки отказывает (вторая защита).

## Репозиторий apt

У VATelse свой список: `publish_linux.sh` заменяет `/var/www/vatelse/apt` целиком и пишет в
него только пакеты VATelse, а `/apt/pool/` переадресует на `tsibul/vatelse-releases`. Общий
список с ним стёр бы пакеты друг друга, поэтому у Measure Twice отдельный корень:

- адрес: `https://vatelse.eu/apt/measure-twice` (вопрос mt-deb-1);
- папка на сервере: `/var/www/vatelse/apt-measure-twice` (рядом, не внутри папки VATelse);
- строка пользователя:
  `deb [arch=amd64 signed-by=/etc/apt/keyrings/measure-twice.gpg] https://vatelse.eu/apt/measure-twice stable main`;
- в папке: `dists/stable/{Release,InRelease,Release.gpg}`,
  `dists/stable/main/binary-amd64/Packages{,.gz}`, открытый ключ `measure-twice.gpg`;
- пакетов на сервере нет: `pool/v<версия>/<файл>.deb` nginx переадресует на файл выпуска
  GitHub `https://github.com/tsibul/process_paths/releases/download/v<версия>/<файл>.deb`
  (репозиторий открытый, вход не нужен).

## Ключ подписи

gpg-ключ «VATelse packages <noreply@vatelse.eu>» из связки заказчика (уже создан) —
вопрос mt-deb-2. Подписывает `packaging/apt_index.py` на компьютере заказчика; закрытый ключ
не читается и не копируется, наружу идёт только открытый (`gpg --export`).

## CI (`.github/workflows/windows-build.yml`)

- Задание `linux`: после архива — `packaging/build_deb.py`, отдельный артефакт
  `measure_twice-linux-deb`; артефакт `.tar.gz` не меняется.
- Задание `release` (по тегу): `.deb` добавляется в файлы выпуска GitHub рядом с `.tar.gz` и
  `setup.exe`, под своим именем.

## Выпуск (делает заказчик, после выпуска GitHub)

```bash
packaging/publish_apt.sh <версия>
```

Скрипт: скачивает `.deb` из выпуска `v<версия>` (`gh release download`), строит и
подписывает список (gpg спросит пароль ключа), кладёт его на сервер одним ssh (папка
заменяется целиком), проверяет: сайт отдаёт тот же `InRelease`, пакет переадресуется на
выпуск и размер совпадает.

## Что нужно на сайте (`VATelse/site`, не в этой ветке)

1. nginx (`server/deploy/nginx-vatsite.conf`), рядом с `location /apt/`:

```nginx
  # The apt index of Measure Twice: dists/ and measure-twice.gpg, put there by
  # packaging/publish_apt.sh of Measure Twice. The packages are assets of the GitHub
  # release v<version> of tsibul/process_paths.
  location /apt/measure-twice/ {
    alias /var/www/vatelse/apt-measure-twice/;
    autoindex off;
    types {
    }
    default_type application/octet-stream;
  }

  location /apt/measure-twice/pool/ {
    rewrite "^/apt/measure-twice/pool/(v[0-9]+\.[0-9]+\.[0-9]+)/(measure-twice_[0-9]+\.[0-9]+\.[0-9]+_amd64\.deb)$" https://github.com/tsibul/process_paths/releases/download/$1/$2 redirect;
    return 404;
  }
```

   nginx берёт самый длинный префикс, поэтому эти блоки не мешают `/apt/` и `/apt/pool/`
   VATelse.
2. Страница установки Measure Twice на Linux: способ apt (команды ниже), способ «один .deb»,
   архив `.tar.gz` — как раньше.

```bash
sudo install -d -m 0755 /etc/apt/keyrings
wget -qO- https://vatelse.eu/apt/measure-twice/measure-twice.gpg | sudo tee /etc/apt/keyrings/measure-twice.gpg >/dev/null
echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/measure-twice.gpg] https://vatelse.eu/apt/measure-twice stable main" | sudo tee /etc/apt/sources.list.d/measure-twice.list >/dev/null
sudo apt update
sudo apt install measure-twice
```

3. Кнопка Download для Linux: по-прежнему `.tar.gz`, или `.deb` — решает заказчик (mt-deb-4).

## Открытые вопросы

- mt-deb-1. Адрес репозитория `https://vatelse.eu/apt/measure-twice`, папка
  `/var/www/vatelse/apt-measure-twice`. Да?
- mt-deb-2. Подписывать тем же ключом «VATelse packages». Да?
- mt-deb-3. Имя пакета и команды `measure-twice`. Да?
- mt-deb-4. Кнопка Download на сайте для Linux: оставить `.tar.gz` (обновляется из программы),
  `.deb` — в инструкции. Да?
- Не проверено: `StartupWMClass` (программа не задаёт имя приложения Qt) — значок окна в
  панели GNOME может не совпасть с пунктом меню; проверить на установленном пакете.
- Версия в ветке — 0.1.4; номер 0.1.5 ставится отдельно, перед тегом.
