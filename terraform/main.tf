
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
    user_hash          = "v0.0.28"
    runtime            = "golang121"
    entrypoint         = "start_compute.StartComputeInstances"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "ajevd0tfv30vuibuhv6v"
    content {
        zip_filename = "functions/compute.zip"
    }
}

resource "yandex_function" "start-compute-gpu-tf" {
    name               = "start-compute-gpu-tf"
    description        = "Test function to start compute instance"
    user_hash          = "v0.0.28"
    runtime            = "golang121"
    entrypoint         = "start_compute.StartComputeInstancesGPU"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "ajevd0tfv30vuibuhv6v"
    content {
        zip_filename = "functions/compute.zip"
    }
}

resource "yandex_function" "start-compute-gpu-agent-tf" {
    name               = "start-compute-gpu-agent-tf"
    description        = "Test function to start compute instance for agents"
    user_hash          = "v0.0.28"
    runtime            = "golang121"
    entrypoint         = "start_compute.StartComputeInstancesGPUAgent"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "ajevd0tfv30vuibuhv6v"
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
    service_account_id = "ajevd0tfv30vuibuhv6v"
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
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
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
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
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
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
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
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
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
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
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
    service_account_id = "ajevd0tfv30vuibuhv6v"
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
# сами ключи и ростер студентов — только в Lockbox, в репозиторий не попадают.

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
    gitlab_version   = try(one(data.yandex_lockbox_secret.gitlab[*].current_version).id, "")
    defence_version  = try(one(data.yandex_lockbox_secret.defence[*].current_version).id, "")
    telegram_version = try(one(data.yandex_lockbox_secret.telegram[*].current_version).id, "")
}

variable "gitlab_token_secret" {
    type    = string
    default = ""   # id секрета Vault с ключом GITLAB_TOKEN (токен Owner dl-ftiad, read-only достаточно)
}

variable "defence_secrets" {
    type    = string
    default = ""   # id секрета Vault с ключами ASSISTANT_TOKENS и ROSTER ({"<ник>": "ФИО"})
}

resource "yandex_function" "gitlab-grade-hook-tf" {
    count              = var.gitlab_token_secret == "" ? 0 : 1
    name               = "gitlab-grade-hook-tf"
    user_hash          = "v1"
    description        = "Save GitLab autograder job results to YDB (gitlab_grade_events)"
    runtime            = "python314"
    entrypoint         = "index.handler"
    memory             = "128"
    execution_timeout  = "120"
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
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

resource "yandex_function" "defence-tf" {
    count              = var.defence_secrets == "" ? 0 : 1
    name               = "defence-tf"
    user_hash          = "v1"
    description        = "Defence grades page for assistants (token links, YDB)"
    runtime            = "python314"
    entrypoint         = "index.handler"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        HOMEWORKS    = "[]"   # заполняется при релизе домашек: [{"id": "hw-mlp", "deadline": "...", "max_points": 100}]
    }
    secrets {
        id                   = var.defence_secrets
        version_id           = local.defence_version
        key                  = "ASSISTANT_TOKENS"
        environment_variable = "ASSISTANT_TOKENS"
    }
    secrets {
        id                   = var.defence_secrets
        version_id           = local.defence_version
        key                  = "ROSTER"
        environment_variable = "ROSTER"
    }
    content {
        zip_filename = "functions/defence.zip"
    }
}

# Публичная таблица результатов: имена студентов — из того же секрета, что у страницы защит.
resource "yandex_function" "results2027-tf" {
    count              = var.defence_secrets == "" ? 0 : 1
    name               = "results2027-tf"
    user_hash          = "v1"
    description        = "Results table for the 2027 flow: autograder runs + defence grades, public"
    runtime            = "python314"
    entrypoint         = "results.handler"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        HOMEWORKS    = "[]"   # same list as defence-tf
    }
    secrets {
        id                   = var.defence_secrets
        version_id           = local.defence_version
        key                  = "ROSTER"
        environment_variable = "ROSTER"
    }
    content {
        zip_filename = "functions/results2027.zip"
    }
}

variable "telegram_secrets" {
    type    = string
    default = ""   # id секрета Vault с ключами TELEGRAM_BOT_TOKEN (бот курса) и TELEGRAM_LINK_KEY
}

# Привязка Telegram: бот зовёт её, когда студент открыл t.me/<бот>?start=<hash>.
# Хеш — сам пропуск, токен бота этой функции не нужен.
resource "yandex_function" "telegram-bind-tf" {
    count              = var.telegram_secrets == "" || var.defence_secrets == "" ? 0 : 1
    name               = "telegram-bind-tf"
    user_hash          = "v1"
    description        = "Bind a Telegram chat to a student by the link hash (called by the course bot)"
    runtime            = "python314"
    entrypoint         = "index.handler_bind"
    memory             = "128"
    execution_timeout  = "30"
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    secrets {
        id                   = var.defence_secrets
        version_id           = local.defence_version
        key                  = "ROSTER"
        environment_variable = "ROSTER"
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

# Разбор очереди уведомлений: каждую минуту, с токеном бота.
resource "yandex_function" "telegram-drain-tf" {
    count              = var.telegram_secrets == "" ? 0 : 1
    name               = "telegram-drain-tf"
    user_hash          = "v1"
    description        = "Send queued notifications to bound Telegram chats (timer)"
    runtime            = "python314"
    entrypoint         = "index.handler_drain"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
    }
    secrets {
        id                   = var.telegram_secrets
        version_id           = local.telegram_version
        key                  = "TELEGRAM_BOT_TOKEN"
        environment_variable = "TELEGRAM_BOT_TOKEN"
    }
    content {
        zip_filename = "functions/telegram_notify.zip"
    }
}

resource "yandex_function_trigger" "telegram-drain-timer" {
    count           = var.telegram_secrets == "" ? 0 : 1
    name            = "telegram-drain-timer"
    description     = "Drain the notification queue every minute"
    function {
        id = yandex_function.telegram-drain-tf[0].id
    }
    timer {
        cron_expression = "* * * * *"
    }
}

# /grades бота: оценки и накоп студента по chat_id (та же математика, что results2027).
resource "yandex_function" "telegram-grades-tf" {
    count              = var.telegram_secrets == "" || var.defence_secrets == "" ? 0 : 1
    name               = "telegram-grades-tf"
    user_hash          = "v1"
    description        = "Student's grades and total for the bound Telegram chat (called by the course bot)"
    runtime            = "python314"
    entrypoint         = "index.handler_grades"
    memory             = "128"
    execution_timeout  = "60"
    service_account_id = "ajeg6pgmfcbnqvosbefc"
    environment = {
        YDB_DATABASE = "/ru-central1/b1gdun28gk5uj1a2cirj/etnis546o87uog4k54km"
        YDB_ENDPOINT = "grpcs://ydb.serverless.yandexcloud.net:2135"
        HOMEWORKS    = "[]"   # same list as defence-tf
    }
    secrets {
        id                   = var.defence_secrets
        version_id           = local.defence_version
        key                  = "ROSTER"
        environment_variable = "ROSTER"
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
