# Один шлюз = одна функция: всё дерево путей (/, /hw/<name>, /api/...) уходит в функцию как есть.
# Прямой URL функции любой путь схлопывает в "/", поэтому человеческие страницы ходят через шлюз.
openapi: 3.0.0
info:
  title: ${title}
  version: "1.0.0"
paths:
  /:
    get:
      x-yandex-cloud:
        function:
          id: ${function_id}
          service_account_id: ${service_account_id}
    post:
      x-yandex-cloud:
        function:
          id: ${function_id}
          service_account_id: ${service_account_id}
  /{path}:
    get:
      parameters: [{name: path, in: path, required: true, schema: {type: string}}]
      x-yandex-cloud:
        function:
          id: ${function_id}
          service_account_id: ${service_account_id}
    post:
      parameters: [{name: path, in: path, required: true, schema: {type: string}}]
      x-yandex-cloud:
        function:
          id: ${function_id}
          service_account_id: ${service_account_id}
