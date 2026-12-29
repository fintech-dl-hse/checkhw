
terraform {
  required_providers {
    yandex = {
      source = "yandex-cloud/yandex"
    }
  }
  required_version = ">= 0.13"

  backend "s3" {
    endpoints = {
      s3 = "https://storage.yandexcloud.net"
    }
    bucket = "fintech-dl-hse-terraform-state"
    region = "ru-central1"
    key    = "terraform_state.tfstate"

    skip_region_validation      = true
    skip_credentials_validation = true
    skip_requesting_account_id  = true # Необходимая опция Terraform для версии 1.6.1 и старше.
    skip_s3_checksum            = true # Необходимая опция при описании бэкенда для Terraform версии 1.6.3 и старше.
  }
}

provider "yandex" {
  zone = "ru-central1-d"
  cloud_id                 = "b1gdun28gk5uj1a2cirj"
  folder_id                = "b1gtgl0ktbrjt750ihta"
}

resource "yandex_function" "start-compute-tf" {
    name               = "start-compute-tf"
    description        = "Test function to start compute instance"
    user_hash          = "v0.0.29"
    runtime            = "golang121"
    entrypoint         = "start_compute.StartComputeInstances"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    content {
        zip_filename = "functions/compute.zip"
    }
}

resource "yandex_function" "start-compute-gpu-tf" {
    name               = "start-compute-gpu-tf"
    description        = "Test function to start compute instance"
    user_hash          = "v0.0.29"
    runtime            = "golang121"
    entrypoint         = "start_compute.StartComputeInstancesGPU"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    content {
        zip_filename = "functions/compute.zip"
    }
}

resource "yandex_function" "start-compute-gpu-agent-tf" {
    name               = "start-compute-gpu-agent-tf"
    description        = "Test function to start compute instance for agents"
    user_hash          = "v0.0.29"
    runtime            = "golang121"
    entrypoint         = "start_compute.StartComputeInstancesGPUAgent"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    content {
        zip_filename = "functions/compute.zip"
    }
}


resource "yandex_function" "stop-compute-tf" {
    name               = "stop-compute-tf"
    description        = "Test function to stop compute instance"
    user_hash          = "v0.0.28"
    runtime            = "golang121"
    entrypoint         = "stop_compute.StopComputeInstance"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    content {
        zip_filename = "functions/compute.zip"
    }
}

resource "yandex_function" "homeworks-info-tf" {
    name               = "homeworks-info-tf"
    description        = "Get HTML summary grades table"
    user_hash          = "v0.0.88"
    runtime            = "python314"
    entrypoint         = "index.handler_summary"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    content {
        zip_filename = "functions/grades.zip"
    }
}

resource "yandex_function" "homeworks-info-detailed-tf" {
    name               = "homeworks-info-detailed-tf"
    description        = "Get HTML detailed grades table"
    user_hash          = "v0.0.88"
    runtime            = "python314"
    entrypoint         = "index.handler_detailed"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    content {
        zip_filename = "functions/grades.zip"
    }
}

resource "yandex_function" "homeworks-info-save-fio-tf" {
    name               = "homeworks-info-save-fio-tf"
    description        = "Save FIO to ydb"
    user_hash          = "v0.0.88"
    runtime            = "python314"
    entrypoint         = "index.save_user_info"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    content {
        zip_filename = "functions/grades.zip"
    }
}


resource "yandex_function" "homeworks-info-save-exam-grades-tf" {
    name               = "homeworks-info-save-exam-grades-tf"
    description        = "Truncate + replace exam_grades in ydb (token-authed; called by the bot)"
    user_hash          = "v0.0.86"
    runtime            = "python314"
    entrypoint         = "index.save_exam_grades"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    secrets {
        # Lockbox secret holding the exam-grades token. The bot must send the
        # same value as the `token` query param.
        id                   = "e6qtahn8s9vh5rhfkrfn"
        version_id           = "e6qi6uft2qj6muqhe3jj"
        key                  = "EXAM_GRADES_SECRET_TOKEN"
        environment_variable = "EXAM_GRADES_SECRET_TOKEN"
    }
    content {
        zip_filename = "functions/grades.zip"
    }
}


resource "yandex_function" "handle-github-hook-tf" {
    name               = "handle-github-hook-tf"
    description        = "Save github hook data to YDB"
    user_hash          = "v0.0.5"
    runtime            = "python314"
    entrypoint         = "index.handler"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    secrets {
        id                   = "e6q31h455j5s3qkaaalk"
        version_id           = "e6q5c35paanvd6mc8m0h"
        key                  = "HITHUB_WEBHOOK_SECRET_TOKEN"
        environment_variable = "HITHUB_WEBHOOK_SECRET_TOKEN"
    }
    content {
        zip_filename = "functions/github_actions_hook.zip"
    }
}


resource "yandex_function" "check-letters-tf" {
    name               = "check-letters-tf"
    description        = "Check letters hw submit"
    user_hash          = "v0.0.14"
    runtime            = "golang119"
    entrypoint         = "letters.Handler"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    mounts {
        name = "fintech-dl-hse-letters-answers"
        mode = "ro"
        object_storage {
            bucket = "fintech-dl-hse-letters-answers"
        }
    }
    content {
        zip_filename = "functions/letters.zip"
    }
}


# Поток 2027: оценки идут из GitLab-класса (gitlab_classroom), страница защит — assistants only.
# Функции включаются, только когда указаны id секретов Vault (переменные terraform):
# иначе `apply` падает на несуществующем секрете и тянет за собой остальное.
# Значения переменных — в terraform.tfvars (id секретов секретами не являются);
# сами ключи — только в Lockbox, в репозиторий не попадают.

# Актуальная версия секрета берётся сама, чтобы не вписывать id версии руками.
# Считывание секрета — только когда id задан (иначе ресурса нет).
data "yandex_lockbox_secret" "gitlab" {
    count     = var.gitlab_token_secret == "" ? 0 : 1
    secret_id = var.gitlab_token_secret
}

data "yandex_lockbox_secret" "defence" {
    count     = var.defence_secrets == "" ? 0 : 1
    secret_id = var.defence_secrets
}

data "yandex_lockbox_secret" "telegram" {
    count     = var.telegram_secrets == "" ? 0 : 1
    secret_id = var.telegram_secrets
}

locals {
  # Домашки потока 2027: срок — две недели с момента выдачи (решение Дмитрия 29.12.2026).
  # Править при каждом release: id, дата выдачи + 14 дней, максимум баллов автогрейдера.
  homeworks = jsonencode([
    {id = "hw-mlp", deadline = "2027-01-12T23:59:59", max_points = 100},
  ])
    gitlab_version   = try(one(data.yandex_lockbox_secret.gitlab[*].current_version).id, "")
    defence_version  = try(one(data.yandex_lockbox_secret.defence[*].current_version).id, "")
    telegram_version = try(one(data.yandex_lockbox_secret.telegram[*].current_version).id, "")
    # Serverless YDB курса. В terraform не создаётся: база с таким путём сейчас не найдена (29.12.2026).
    ydb_database = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
}

variable "gitlab_token_secret" {
    type    = string
    default = ""   # id секрета Vault с ключом GITLAB_TOKEN (токен Owner dl-ftiad, read-only достаточно)
}

variable "defence_secrets" {
    type    = string
    default = ""   # id секрета Vault с ключом ASSISTANT_TOKENS
}

resource "yandex_function" "gitlab-grade-hook-tf" {
    count              = var.gitlab_token_secret == "" ? 0 : 1
    name               = "gitlab-grade-hook-tf"
    user_hash          = "v9"
    description        = "Save GitLab autograder job results to YDB (gitlab_grade_events)"
    runtime            = "python314"
    entrypoint         = "index.handler"
    memory             = "128"
    execution_timeout  = "120"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        GITLAB_URL   = "https://git.cs.hse.ru"
    }
    secrets {
        id                   = var.gitlab_token_secret
        version_id           = local.gitlab_version
        key                  = "GITLAB_TOKEN"
        environment_variable = "GITLAB_TOKEN"
    }
    content {
        zip_filename = "functions/gitlab_grade_hook.zip"
    }
}

# Выдача домашки по решённому квизу: бот курса присылает chat_id + имя домашки, функция
# создаёт репозиторий студенту (та же логика, что `gitlab-classroom release --student`).
# Публичная, поэтому под общим ключом RELEASE_KEY (он же — в конфиге бота).
resource "yandex_function" "gitlab-release-tf" {
    count              = var.gitlab_token_secret == "" ? 0 : 1
    name               = "gitlab-release-tf"
    user_hash          = "v1"
    description        = "Release a homework repo to the student who passed the topic quiz (called by the course bot)"
    runtime            = "python314"
    entrypoint         = "index.handler"
    memory             = "128"
    execution_timeout  = "120"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        GITLAB_URL   = "https://git.cs.hse.ru"
        # gitlab_classroom: поток и webhook оценок для создаваемых проектов.
        GITLAB_CLASSROOM_YEAR = "2027"
        GRADE_HOOK_URL        = "https://functions.yandexcloud.net/${yandex_function.gitlab-grade-hook-tf[0].id}"
    }
    secrets {
        id                   = var.gitlab_token_secret
        version_id           = local.gitlab_version
        key                  = "GITLAB_TOKEN"
        environment_variable = "GITLAB_TOKEN"
    }
    secrets {
        id                   = var.gitlab_token_secret
        version_id           = local.gitlab_version
        key                  = "RELEASE_KEY"
        environment_variable = "RELEASE_KEY"
    }
    content {
        zip_filename = "functions/gitlab_release.zip"
    }
}

resource "yandex_function" "defence-tf" {
    count              = var.defence_secrets == "" || var.gitlab_token_secret == "" ? 0 : 1
    name               = "defence-tf"
    user_hash          = "v2"
    description        = "Defence grades page for assistants (token links, YDB)"
    runtime            = "python314"
    entrypoint         = "index.handler"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        HOMEWORKS    = local.homeworks
    }
    secrets {
        id                   = var.defence_secrets
        version_id           = local.defence_version
        key                  = "ASSISTANT_TOKENS"
        environment_variable = "ASSISTANT_TOKENS"
    }
    content {
        zip_filename = "functions/defence.zip"
    }
}

# Публичная таблица результатов: студенты и имена — таблица roster в YDB (снимок гостей GitLab).
resource "yandex_function" "results-tf" {
    count              = var.gitlab_token_secret == "" ? 0 : 1
    name               = "results-tf"
    user_hash          = "v2"
    description        = "Results table for the current flow: autograder runs + defence grades, public"
    runtime            = "python314"
    entrypoint         = "results.handler"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        HOMEWORKS    = local.homeworks
    }
    content {
        zip_filename = "functions/results.zip"
    }
}

variable "telegram_secrets" {
    type    = string
    default = ""   # id секрета Vault с ключом TELEGRAM_LINK_KEY
}

# Привязка Telegram: бот зовёт её, когда студент открыл t.me/<бот>?start=<hash>.
# Хеш — сам пропуск, токен бота этой функции не нужен.
resource "yandex_function" "telegram-bind-tf" {
    count              = var.telegram_secrets == "" || var.gitlab_token_secret == "" ? 0 : 1
    name               = "telegram-bind-tf"
    user_hash          = "v1"
    description        = "Bind a Telegram chat to a student by the link hash (called by the course bot)"
    runtime            = "python314"
    entrypoint         = "index.handler_bind"
    memory             = "128"
    execution_timeout  = "30"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    secrets {
        id                   = var.telegram_secrets
        version_id           = local.telegram_version
        key                  = "TELEGRAM_LINK_KEY"
        environment_variable = "TELEGRAM_LINK_KEY"
    }
    content {
        zip_filename = "functions/telegram_notify.zip"
    }
}

# Очередь уведомлений для бота курса: он опрашивает её и доставляет сам —
# в Telegram из Yandex Cloud хода нет, токен бота облаку не нужен.
resource "yandex_function" "telegram-drain-tf" {
    count              = var.telegram_secrets == "" ? 0 : 1
    name               = "telegram-drain-tf"
    user_hash          = "v1"
    description        = "Notification queue for the course bot: handler_queue lists what is to be delivered"
    runtime            = "python314"
    entrypoint         = "index.handler_queue"
    memory             = "128"
    execution_timeout  = "30"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    content {
        zip_filename = "functions/telegram_notify.zip"
    }
}

# Отметка о доставке: тот же zip, другой entrypoint. Отдельная функция: у прямой ссылки
# функции один entrypoint, а боту нужен и список, и ack.
resource "yandex_function" "telegram-ack-tf" {
    count              = var.telegram_secrets == "" ? 0 : 1
    name               = "telegram-ack-tf"
    user_hash          = "v1"
    description        = "Notification ack for the course bot: handler_ack marks delivered / failed"
    runtime            = "python314"
    entrypoint         = "index.handler_ack"
    memory             = "128"
    execution_timeout  = "30"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    content {
        zip_filename = "functions/telegram_notify.zip"
    }
}

# /grades бота: оценки и накоп студента по chat_id (та же математика, что results).
resource "yandex_function" "telegram-grades-tf" {
    count              = var.telegram_secrets == "" || var.gitlab_token_secret == "" ? 0 : 1
    name               = "telegram-grades-tf"
    user_hash          = "v1"
    description        = "Student's grades and total for the bound Telegram chat (called by the course bot)"
    runtime            = "python314"
    entrypoint         = "index.handler_grades"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        HOMEWORKS    = local.homeworks
    }
    secrets {
        id                   = var.telegram_secrets
        version_id           = local.telegram_version
        key                  = "TELEGRAM_LINK_KEY"
        environment_variable = "TELEGRAM_LINK_KEY"
    }
    content {
        zip_filename = "functions/telegram_notify.zip"
    }
}

# Разовая синхронизация ростера: гости dl-ftiad → таблица roster в YDB. Без таймера:
# вызывается руками перед стартом курса (см. functions/roster_sync/index.py).
resource "yandex_function" "roster-sync-tf" {
    count              = var.gitlab_token_secret == "" ? 0 : 1
    name               = "roster-sync-tf"
    user_hash          = "v2"
    description        = "One-off roster sync: GitLab guests of dl-ftiad -> YDB table roster"
    runtime            = "python314"
    entrypoint         = "index.handler"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "aje2vrnb5es84q89kblm"
    environment = {
        YDB_DATABASE = local.ydb_database
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        # Кто не гость группы, но должен получать ссылки и уведомления (владелец делает домашки как тестовый студент).
        ROSTER_EXTRA = "dtarasov"
    }
    secrets {
        id                   = var.gitlab_token_secret
        version_id           = local.gitlab_version
        key                  = "GITLAB_TOKEN"
        environment_variable = "GITLAB_TOKEN"
    }
    content {
        zip_filename = "functions/roster_sync.zip"
    }
}

# Публичный HTTP-доступ: боту курса, GitLab CI и ссылкам студентов в облаке нечем
# подписать запрос, эти функции вызываются анонимно (авторизация — внутри, по токенам
# и хэшам ссылок). Старые функции открыты руками в консоли — при случае перенести сюда.
resource "yandex_function_iam_binding" "public-anon" {
    for_each = {
        gitlab-grade-hook = yandex_function.gitlab-grade-hook-tf[0]
        defence            = yandex_function.defence-tf[0]
        results            = yandex_function.results-tf[0]
        telegram-bind      = yandex_function.telegram-bind-tf[0]
        telegram-drain     = yandex_function.telegram-drain-tf[0]
        telegram-ack       = yandex_function.telegram-ack-tf[0]
        telegram-grades    = yandex_function.telegram-grades-tf[0]
        roster-sync        = yandex_function.roster-sync-tf[0]
        gitlab-release     = yandex_function.gitlab-release-tf[0]
    }
    function_id = each.value.id
    role        = "serverless.functions.invoker"
    members     = ["system:allUsers"]
}

# Человеческие страницы — через API Gateway: у шлюза свой служебный домен вида
# <id>.<10 символов>.apigw.yandexcloud.net (смотреть в консоли), и пути доходят до функции как есть (прямой URL функции схлопывает их в "/"). Один шлюз на
# функцию, чтобы абсолютные ссылки и fetch('/api/...') в страницах работали без правок.
resource "yandex_api_gateway" "pages" {
    for_each = {
        defence = { fn = yandex_function.defence-tf[0], title = "defence" }
        results = { fn = yandex_function.results-tf[0], title = "results" }
    }
    name        = "course-${each.key}-gw"
    description = "Course: ${each.key} page -> function ${each.value.fn.name}"
    spec = templatefile("${path.module}/gateways/function_proxy.yaml.tpl", {
        title              = each.value.title
        function_id        = each.value.fn.id
        service_account_id = "aje2vrnb5es84q89kblm"
    })
}

# Переименования без пересоздания: id функций, шлюзов и их домены не меняются.
moved {
    from = yandex_function.results2027-tf
    to   = yandex_function.results-tf
}

moved {
    from = yandex_function_iam_binding.public-2027
    to   = yandex_function_iam_binding.public-anon
}

moved {
    from = yandex_function_iam_binding.public-anon["results2027"]
    to   = yandex_function_iam_binding.public-anon["results"]
}

moved {
    from = yandex_api_gateway.pages-2027
    to   = yandex_api_gateway.pages
}

moved {
    from = yandex_api_gateway.pages["results2027"]
    to   = yandex_api_gateway.pages["results"]
}
