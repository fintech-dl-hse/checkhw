# gitlab-classroom

Класс в GitLab ФКН (https://git.cs.hse.ru) вместо GitHub Classroom, с потока 2027.
Код — только здесь, в checkhw на GitHub; в GitLab лежат эталоны домашек и
репозитории студентов, зеркал и расписаний нет.

```
dl-ftiad/                        студенты — Guest, проекты создают только Owners
├── hw/hw-<имя>/                 эталон: шаблон + .gitlab-ci.yml + homework.json + grade.py, hook.py; студенты Reporter
└── 2027/<ник>/hw-<имя>/         копия эталона; студент Developer в своей подгруппе, main защищён от force-push
```

## Команды

```bash
set -a; . ~/.config/fintech-dl-course/gitlab.env; set +a   # токен Owner группы dl-ftiad
cd ~/workspace/checkhw && git pull

python3 -m gitlab_classroom info                       # что сейчас в группе
python3 -m gitlab_classroom check mlp                  # описание домашки сходится с шаблонным ноутбуком?
python3 -m gitlab_classroom sync mlp [--dry-run]       # собрать dl-ftiad/hw/hw-mlp из шаблона GitHub + файлов отсюда
python3 -m gitlab_classroom roster [--apply]           # 2027/<ник> + Developer, Reporter на hw/ — для всех гостей группы
python3 -m gitlab_classroom release mlp --student <ник> | --all [--apply]
python3 -m gitlab_classroom release mlp --all --update [--apply]   # выданные проекты: всё, кроме ноутбука, до эталона
```

`welcome --student <ник> | --all [--apply]` — личный репозиторий `2027/<ник>/welcome` с
README и персональной ссылкой `t.me/<бот>?start=<hash>`: открыв её своим аккаунтом,
студент привязывает Telegram и получает уведомления об оценках (автогрейдер — новый
лучший результат; оценка защиты). Hash = усечение HMAC-SHA256(ник, ключ); ключ —
`FINTECH_DL_COURSE_TELEGRAM_LINK_KEY` в `gitlab.env` (тот же — в секрете функции
`telegram-bind-tf`), ник бота — `TELEGRAM_BOT_USERNAME` (по умолчанию `fintech_dl_hse_bot`).
Ссылка детерминирована, поэтому повторный `welcome` ничего не меняет у тех, у кого уже есть.

`roster` и `release` без `--apply` только печатают план. То же самое —
`scripts/gitlab-classroom`. PAT организации для клонирования шаблонов берётся из
URL remote origin рабочей копии checkhw (или `GITHUB_TOKEN`).

Домашка описывается в `homeworks/<имя>.json`: ноутбук, маркеры ячеек с решением
(определение класса/функции из задания), номера тестовых ячеек эталона с баллами
(в сумме 100), теги раннера. Шаблон домашки — `fintech-dl-hse/hw-<имя>` на GitHub.

`sync` перед коммитом линтует стуб (`POST /ci/lint`): этот GitLab (19.2 CE)
не знает ключ `concurrency` в джобе — с ним пайплайн падает до подбора раннера.
Отмена устаревших пайплайнов — `interruptible: true` + проектная настройка
`auto_cancel_pending_pipelines=enabled` (ставится при выдаче).

При выдаче сначала разрешается job token, потом коммитится стуб: коммит сразу
создаёт пайплайн, и его джоб не должен начать клонировать эталон раньше
разрешения. `sync` и `release --update` сравнивают файлы с эталоном по хешам
(`repository/tree`, без скачивания). Ретраи API: GET/PUT — на 5xx, 429 и сбой
сети; POST — только на 429 (создание не повторяют).

Роли: студент — Guest в корне (унаследовано), Developer — прямое членство в
своей подгруппе. GitLab запрещает прямую роль ниже унаследованной, поэтому
`ensure_member` смотрит эффективную роль: если она уже не ниже нужной (владелец
группы в роли тестового студента), членство не меняется.

## Как проверяется (пайплайн студента)

`.gitlab-ci.yml` студента — канонический стуб (`templates/student.gitlab-ci.yml`):
клонирует эталон по `CI_JOB_TOKEN`, запускает оттуда `grade.py`, в `after_script`
— `hook.py`. Всё остальное в репозитории студента на проверку не влияет.

`grade.py` собирает ноутбук заново: ячейки с решением — из ноутбука студента
(находятся по маркерам, вне комментариев; при дубликатах берётся последняя —
как и при выполнении ноутбука), всё остальное — из эталона. Прочие ячейки
студента не выполняются — весь код решения должен быть в ячейке с заданием,
в отчёте это предупреждается. Каждый тест эталона выполняется отдельной
ячейкой, «OK» напечатать вместо прохождения теста нельзя; строки эталона между
вызовами тестов остаются перед своим тестом. Итог — `GRADE X/Y` в логе (целые
баллы, округление один раз, половина вверх), `grade.json` и `executed.ipynb` —
артефакты джоба. Если не выполнился ни один тест (сломано окружение раннера),
строки `GRADE` нет, `grade.json` содержит `score: null`, код выхода 2 — функция
оценок такой прогон игнорирует. Код студента выполняется в одном ядре с тестами
— как и на GitHub; от намеренной подмены спасают скрытые тесты и защита.

`hook.py` (after_script) отправляет в Яндекс Cloud Function (`GRADE_HOOK_URL`,
групповая CI-переменная) только идентификаторы `{project_path, job_id,
pipeline_id, sha, status}`. Функция сама достаёт из GitLab статус, время, лог и
`.gitlab-ci.yml` джоба (джоб `grade`, ветка `main`, источник — push, стуб
байт-в-байт равен эталонному) и пишет в YDB запись в формате вебхука GitHub:
`sender` = ник, `repo_name` = `hw-<имя>-<ник>`, `completed_at_str` = ISO,
`check_run_summary` = `GRADE X/Y`. Функция оценок и штрафы не меняются.
Код возврата after_script не влияет на статус джоба — это намеренно: красный
джоб функция должна игнорировать, а оценка посчитана. След доставки пишется в
артефакт `hook.json` (`delivered`, `attempts`, `error`); надёжное закрытие
пропусков — сверка в функции (Яндекс-часть).

## Раннер

Групповой, тег `course-cpu` (регистрация — при появлении доступа к Яндексу).
Окружение раннера: `nbformat`, `nbclient`, `ipykernel`, `requests`, библиотеки
домашки; путь к Python — `python` в `homeworks/<имя>.json` (по умолчанию conda
`jupyter-actions`, как у GitHub-раннера). Shared-раннеров на git.cs.hse.ru нет.

## Статус

- Сделано (21.12.2026): студенты — Guest в `dl-ftiad`, проекты создают только
  Maintainer+; `dl-ftiad/hw/hw-mlp` собран из шаблона GitHub; тестовому студенту
  выдан https://git.cs.hse.ru/dl-ftiad/2027/dtarasov/hw-mlp (файлы = эталон,
  `main` защищён, job token разрешён, стуб проходит линт). Пайплайн ждёт раннера.
- `roster --apply` на всех 63 студентов и `release --all` — не запускались, ждут
  отмашки; `roster` без `--apply` показывает план.
- Не сделано (ждёт доступа к Яндексу): раннер с тегом `course-cpu`, функция
  `gitlab_grade_hook` и её `read_api`-токен в Lockbox, `GRADE_HOOK_URL`.
- Уведомления: `welcome`, функция `telegram_notify` (привязка по hash + очередь
  `notifications`), команды бота `/start <hash>` и `/grades`. Облако только складывает
  уведомления в очередь, доставляет бот курса (в Telegram из Yandex Cloud хода нет):
  в облаке нужен лишь секрет с `TELEGRAM_LINK_KEY`. Студенты и имена — гости группы
  `dl-ftiad` в GitLab; отдельного списка нет. Один раз перед стартом курса (и когда
  появились поздние студенты, после `welcome --all --apply`) список снимается в таблицу
  `roster` в YDB — функция `roster-sync-tf`, руками, без таймера:
  `curl -X POST -H "X-Gitlab-Token: $FINTECH_DL_COURSE_GITLAB_OWNER_TOKEN" https://functions.yandexcloud.net/<id>`
  → `{"synced": 63}`. Функции читают таблицу и в GitLab не ходят.
