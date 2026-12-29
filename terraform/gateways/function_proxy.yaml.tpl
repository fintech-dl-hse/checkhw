# Один шлюз = одна функция: всё дерево путей (/, /hw/<name>, /api/hw/<name>, /api/...)
# уходит в функцию как есть. Прямой URL функции любой путь схлопывает в "/", поэтому
# человеческие страницы ходят через шлюз.
#
# Параметр пути в Яндекс API Gateway ловит ровно один сегмент (жадного {path+} нет),
# поэтому маршруты перечислены по глубине: 1, 2 и 3 сегмента.
openapi: 3.0.0
info:
  title: ${title}
  version: "1.0.0"
paths:
  /:
    get:
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
    post:
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
  /{s0}:
    get:
      parameters:
        - {name: s0, in: path, required: true, schema: {type: string}}
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
    post:
      parameters:
        - {name: s0, in: path, required: true, schema: {type: string}}
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
  /{s0}/{s1}:
    get:
      parameters:
        - {name: s0, in: path, required: true, schema: {type: string}}
        - {name: s1, in: path, required: true, schema: {type: string}}
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
    post:
      parameters:
        - {name: s0, in: path, required: true, schema: {type: string}}
        - {name: s1, in: path, required: true, schema: {type: string}}
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
  /{s0}/{s1}/{s2}:
    get:
      parameters:
        - {name: s0, in: path, required: true, schema: {type: string}}
        - {name: s1, in: path, required: true, schema: {type: string}}
        - {name: s2, in: path, required: true, schema: {type: string}}
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
    post:
      parameters:
        - {name: s0, in: path, required: true, schema: {type: string}}
        - {name: s1, in: path, required: true, schema: {type: string}}
        - {name: s2, in: path, required: true, schema: {type: string}}
      x-yc-apigateway-integration:
        type: cloud_functions
        function_id: ${function_id}
        service_account_id: ${service_account_id}
