# Значения переменных для terraform apply (CI). Здесь только id секретов Lockbox —
# сами ключи в репозиторий не попадают. Пустое значение = функция выключена (count = 0).
defence_secrets     = "" # ASSISTANT_TOKENS
telegram_secrets    = "" # TELEGRAM_LINK_KEY
gitlab_token_secret = "" # GITLAB_TOKEN (Owner dl-ftiad)
