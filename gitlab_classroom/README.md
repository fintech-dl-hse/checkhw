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
групповая CI-переменная) только идентификаторы `{CI_PROJECT_PATH, CI_JOB_ID,
CI_PIPELINE_ID, CI_COMMIT_SHA, CI_JOB_STATUS}` — оценка в запросе не едет, функция
сама читает джоб и его лог из GitLab и пишет строку в YDB `gitlab_grade_events`
(`GRADE X/Y` из лога, NULL, если строки нет). Запрос сам по себе ничего не
доказывает, секрета на входе нет; токен GitLab нужен только для чтения.

Ждать в хуке конца джоба нельзя (джоб сам ждёт хук), а GitLab отдаёт лог живого
джоба без последней секции — поэтому из after_script функция обычно отвечает
`{"deferred": true}`, а строку с оценкой кладёт **webhook джобов** группы
`dl-ftiad/2027` (job events, тот же URL): он приходит, когда джоб уже завершён,
с финальным статусом и полным логом. Код возврата after_script на статус джоба
не влияет; след доставки — артефакт `hook.json` (`delivered`, `attempts`, `error`).

## Раннер

Групповой, тег `course-cpu`: VM Яндекс Облака `153.51.180.182` (compute-vm-8-16),
shell-раннер `gitlab-runner` 19.7, `concurrent = 1` (каталог `/tmp/hw-src` общий).
Ставится ролью `course-gitlab-runner` репозитория `mrsndmn/infra` — руками на
машине ничего менять не надо. Окружение проверок — conda `jupyter-actions`
(`/data/bin/miniconda3/envs/jupyter-actions/bin/python`), закреплённое спеком
в роли; путь к Python — `python` в `homeworks/<имя>.json`. Shared-раннеров на
git.cs.hse.ru нет.

## Статус

- Сделано (29.12.2026): ростер 63 + dtarasov в YDB; `welcome --all --apply`;
  раннер `course-cpu` на VM Яндекс Облака; функция `gitlab_grade_hook`
  (`GRADE_HOOK_URL` — групповая CI-переменная), webhook джобов студенческих
  проектов ставит `release` (`--hook-url`, по умолчанию `$GRADE_HOOK_URL`);
  уведомления: `telegram_notify` (bind / queue / ack / grades), бот доставляет.
- Проверено на тестовом студенте `dtarasov/hw-mlp`: push → джоб на `course-cpu` →
  `GRADE 0/100` → webhook → строка в `gitlab_grade_events` → уведомление в Telegram.
- `HOMEWORKS` в `terraform/main.tf` (`local.homeworks`): срок домашки — две недели с
  момента выдачи; при каждом `release` добавлять строку и пушить checkhw.
- Страницы за API Gateway (служебный домен шлюза — в консоли, формат
  `<id>.<10 символов>.apigw.yandexcloud.net`; спека пропускает пути глубиной до 3 сегментов):
  results — https://d5d284bbmki7q92pcfbd.sive1a5y.apigw.yandexcloud.net ,
  defence — https://d5dv882l63uvahmhlvdt.sive1a5y.apigw.yandexcloud.net (вход по токен-ссылке).
  Домены стабильны, пока шлюз не пересоздаётся; имена ресурсов без года.

