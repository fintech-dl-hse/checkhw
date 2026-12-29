
zip-functions:
	(rm functions/compute.zip || true) && zip -r -x "*__pycache__*" -j functions/compute.zip functions/compute
	(rm functions/grades.zip || true)  && zip -r -x "*__pycache__*" -j functions/grades.zip functions/grades
	(rm functions/github_actions_hook.zip || true)  && zip -r -x "*__pycache__*" -j functions/github_actions_hook.zip functions/github_actions_hook
	(rm functions/letters.zip || true)  && zip -r -x "*__pycache__*" -j functions/letters.zip functions/letters
	(rm functions/gitlab_grade_hook.zip || true)  && zip -r -x "*__pycache__*" -j functions/gitlab_grade_hook.zip functions/gitlab_grade_hook functions/telegram_notify/notify.py
	(rm functions/defence.zip || true)  && zip -r -x "*__pycache__*" -j functions/defence.zip functions/defence functions/telegram_notify/notify.py
	(rm functions/results.zip || true)  && zip -r -x "*__pycache__*" -j functions/results.zip functions/results functions/defence/store.py functions/defence/autograder.py functions/defence/gitlab_roster.py
	(rm functions/telegram_notify.zip || true)  && zip -r -x "*__pycache__*" -j functions/telegram_notify.zip functions/telegram_notify functions/results/results.py functions/defence/store.py functions/defence/autograder.py functions/defence/gitlab_roster.py
	(rm functions/roster_sync.zip || true)  && zip -r -x "*__pycache__*" -j functions/roster_sync.zip functions/roster_sync functions/defence/gitlab_roster.py
	# Функция импортирует gitlab_classroom как пакет (относительные импорты): его файлы лежат в zip
	# по своим путям, а сам index.py — в корне.
	(rm functions/gitlab_release.zip || true) && zip -q -j functions/gitlab_release.zip functions/gitlab_release/index.py
	cd .. && zip -q -r -x "*__pycache__*" terraform/functions/gitlab_release.zip gitlab_classroom/*.py gitlab_classroom/homeworks

validate: zip-functions
	terraform validate

plan: zip-functions
	terraform plan

apply: zip-functions
	terraform apply

destroy: zip-functions
	terraform destroy
