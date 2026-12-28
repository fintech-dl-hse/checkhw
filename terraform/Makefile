
zip-functions:
	(rm functions/compute.zip || true) && zip -rj functions/compute.zip functions/compute
	(rm functions/grades.zip || true)  && zip -rj functions/grades.zip functions/grades
	(rm functions/github_actions_hook.zip || true)  && zip -rj functions/github_actions_hook.zip functions/github_actions_hook
	(rm functions/letters.zip || true)  && zip -rj functions/letters.zip functions/letters
	(rm functions/gitlab_grade_hook.zip || true)  && zip -rj functions/gitlab_grade_hook.zip functions/gitlab_grade_hook
	(rm functions/defence.zip || true)  && zip -rj functions/defence.zip functions/defence
	(rm functions/results2027.zip || true)  && zip -rj functions/results2027.zip functions/results2027 functions/defence/store.py functions/defence/autograder.py

validate: zip-functions
	terraform validate

plan: zip-functions
	terraform plan

apply: zip-functions
	terraform apply

destroy: zip-functions
	terraform destroy
