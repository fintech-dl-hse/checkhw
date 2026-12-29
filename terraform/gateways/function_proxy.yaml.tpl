# Один шлюз = одна функция: всё дерево путей (/, /hw/<name>, /api/...) уходит в функцию как есть.
# Прямой URL функции любой путь схлопывает в "/", поэтому человеческие страницы ходят через шлюз.
openapi: 3.0.0
info:
  title: ${title}
  version: "1.0.0"
x-yc-apigateway:
  resources:
    - path: /
      methods: [get, post]
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
    - path: /{path}
      methods: [get, post]
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
