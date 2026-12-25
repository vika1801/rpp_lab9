# Лабораторная работа № 9. Мониторинг сервиса кофейни

FastAPI принимает заказы и отдаёт метрики, Prometheus собирает их каждые 5 секунд, Grafana показывает дашборд «Кофейня». Заказы хранятся в памяти одного процесса. После перезапуска `app` сервис начинает с пустого списка заказов.

## Как загрузить проект на GitHub

1. Распакуйте архив и откройте папку `coffee-lab9` в PowerShell. В ней должны лежать `README.md`, `docker-compose.yml` и папка `.devcontainer`.
2. На GitHub создайте пустой репозиторий, например `coffee-lab9`. Оставьте выключенными создание README, `.gitignore` и лицензии.
3. Выполните команды в папке проекта. Замените `YOUR-LOGIN` и, если нужно, `coffee-lab9` в URL на свои значения. Если Git запросит вход, войдите в аккаунт GitHub.

```powershell
git init -b main
git add .
git commit -m 'Implement coffee shop observability lab'
git remote add origin https://github.com/YOUR-LOGIN/coffee-lab9.git
git push -u origin main
```

4. Обновите страницу репозитория. Откройте **Code → Codespaces → Create codespace on main** и дождитесь терминала.

Справка GitHub по [загрузке локального проекта](https://docs.github.com/en/migrations/importing-source-code/using-the-command-line-to-import-source-code/adding-locally-hosted-code-to-github) и [созданию Codespace](https://docs.github.com/en/codespaces/developing-in-a-codespace/creating-a-codespace-for-a-repository).

## Раздел I. Подготовка

1. `.devcontainer/devcontainer.json` устанавливает Docker с Compose и запускает `python -m pip install -r requirements.txt` при создании Codespace. Чтобы проверить подготовку, выполните в терминале Codespace:

   ```bash
   python -m pip show fastapi uvicorn prometheus-client
   docker compose version
   ```

2. В итоговом `docker-compose.yml` зафиксированы `prom/prometheus:v3.5.0` (9090) и `grafana/grafana:12.1.0` (3000). Сервис `app` добавлен по разделу V. Список сервисов можно проверить командой `docker compose config --services`.

## Раздел II. Сервис заказов

1. Приложение в `main.py` хранит заказы в памяти.
2. Эндпоинты `POST /orders`, `POST /orders/{order_id}/complete` и `GET /health` проверяются командами ниже.
3. Допустимые напитки и цены за порцию — `espresso` 150 ₽, `cappuccino` 220 ₽, `tea` 120 ₽. Принимается целое количество от 1 до 10. Стоимость равна цене порции, умноженной на количество.
4. UUID создаётся перед имитацией оплаты. Оплата всегда успешна и занимает 200 мс. Затем заказ получает статус `in_progress`.

Все запросы выполняйте после запуска из раздела V. Интерфейс OpenAPI доступен по `/docs` на проброшенном порте 8000. Через терминал Codespace можно проверить те же операции:

```bash
curl -i http://localhost:8000/health
curl -i -X POST http://localhost:8000/orders \
  -H 'Content-Type: application/json' \
  -d '{"drink":"espresso","quantity":2}'
```

При создании ожидаются HTTP 201, `total: 300`, `status: in_progress` и UUID в поле `id`. Скопируйте фактический UUID из ответа для следующей команды:

```bash
ORDER_ID='вставьте-UUID-из-ответа'
curl -i -X POST "http://localhost:8000/orders/$ORDER_ID/complete"
curl -i -X POST "http://localhost:8000/orders/$ORDER_ID/complete"
curl -i -X POST http://localhost:8000/orders/00000000-0000-4000-8000-000000000000/complete
curl -i -X POST http://localhost:8000/orders \
  -H 'Content-Type: application/json' \
  -d '{"drink":"tea","quantity":11}'
```

Ожидаемые коды в этом порядке — `200`, `409`, `404`, `422`.

## Раздел III. Структурное логирование

1. Стандартный модуль `logging` выводит по одному JSON-объекту на строку в `stdout`.
2. Каждая запись содержит `timestamp`, `level`, `event`, `order_id`.
3. Создание и завершение заказа дают события `order_created` и `order_completed` уровнем `INFO`. Для одного выполненного заказа обе строки можно получить способом из пункта V.5.

## Раздел IV. Метрики

1. `GET /metrics` возвращает метрики в формате Prometheus.
2. Counter `http_requests_total` содержит метки `method`, `path`, `status`, Histogram `http_request_duration_seconds` — `method`, `path`. Counter `orders_created_total` разбит по `drink`, Gauge `orders_in_progress` содержит число заказов в работе.
3. HTTP-метрики записывает middleware. Из измерений исключены `/health` и `/metrics`.
4. Для завершения заказа метка `path` имеет значение `/orders/{order_id}/complete`. UUID заказов доступны в логах.

После ручных запросов или запуска `scripts/demo.py` проверьте опубликованные метрики:

```bash
curl -fsS http://localhost:8000/metrics | grep -E '^(http_requests_total|http_request_duration_seconds_(bucket|count|sum)|orders_created_total|orders_in_progress)'
```

## Раздел V. Docker Compose и Prometheus

1. `Dockerfile` собирает сервис из `python:3.12-slim`. В Compose сервис называется `app` и публикует порт 8000.
2. Файл `prometheus/prometheus.yml` подключается в контейнер через том. Он задаёт цель `app:8000`, `job_name: app` и интервал 5 секунд.
3. В первом терминале Codespace запустите стек. Переменная задаёт внешний адрес Grafana для ссылок и перенаправлений через прокси Codespaces.

   ```bash
   export GRAFANA_ROOT_URL="https://${CODESPACE_NAME}-3000.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN}/"
   docker compose up --build
   ```

   В панели **Ports** оставьте порты **Private**. Откройте порт 9090 через **Open in Browser**, добавьте `/targets` к адресу и дождитесь `UP` для `app`. [Справка о пробросе портов](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace).
4. Во втором терминале, после перехода цели в `UP`, выполните `python scripts/demo.py`. Скрипт отправит пять `POST /orders` и три запроса завершения. Он выведет фактические ответы и строку `ORDER_ID=...` для первого завершённого заказа.
5. Скопируйте UUID из этой строки и найдите обе записи:

   ```bash
   ORDER_ID='вставьте-UUID-из-вывода-скрипта'
   docker compose logs --no-color --no-log-prefix app | grep -F -- "$ORDER_ID"
   ```

## Раздел VI. Grafana

1. Откройте порт 3000 в **Ports**. При первом запуске штатные учётные данные Grafana — `admin` / `admin`. В меню **Dashboards** откройте «Кофейня». Источник Prometheus и дашборд загружаются автоматически из `grafana/provisioning`. В сети Compose Grafana запрашивает `http://prometheus:9090`.
2. Дашборд содержит три панели Time series.
3. Проверьте, что названия и единицы совпадают с таблицей. Запросы хранятся в `grafana/dashboard.json` в полях `targets[].expr`.

   | Панель | Единица | Принцип запроса |
   | --- | --- | --- |
   | Запросы в секунду | запросов/с | `sum by (path)` от `rate` счётчика HTTP |
   | Доля ошибок | % (0–100) | отношение `increase` счётчика `5xx` к `increase` всех запросов, умноженное на 100 |
   | Время ответа | с | `histogram_quantile` с `rate` и `sum by (le)` для корзин `POST /orders` |

4. Повторите `python scripts/demo.py`. Подождите ещё 5–10 секунд, чтобы Prometheus собрал свежие данные. На дашборде выберите последние 15 минут и проверьте все три панели. Доля `5xx` для успешного прогона равна 0% при наличии запросов. Разрывы вне периода трафика ожидаемы.
5. Чтобы выполнить экспорт в Codespace, откройте **Share → Export** на дашборде и скопируйте JSON в `grafana/dashboard.json` в редакторе Codespace. Если интерфейс предлагает модель, выберите **Classic**. Оставьте UID дашборда `coffee-lab9` и UID источника `prometheus`. Проект уже содержит исходный JSON, из которого Grafana загружает дашборд. [Справка Grafana по экспорту](https://grafana.com/docs/grafana/latest/visualizations/dashboards/share-dashboards-panels/).

## Раздел VII. Оповещение ServiceDown

1. Проверьте правила командой `docker compose exec prometheus promtool check rules /etc/prometheus/alerts.yml`. Условие `up{job="app"} == 0` должно выполняться непрерывно 30 секунд.
2. Откройте `/alerts` на проброшенном порте 9090. Выполните `docker compose stop app` и дождитесь `Firing` (ориентир — 30–45 секунд после остановки).
3. Выполните `docker compose start app`. Дождитесь, когда `/targets` покажет `UP`, а `/alerts` — `Inactive`.
4. Повторите `docker compose stop app`, дождитесь второго перехода в `Firing`, затем снова выполните `docker compose start app`.

## Раздел VIII. Защита

Этот раздел проходит отдельно после проверки результатов в Codespace. Ключевые темы по проекту — JSON-логи, Counter/Gauge/Histogram, кардинальность `path`, запросы PromQL и состояния алерта.

Чтобы сохранить выгруженный из Grafana JSON после проверки, выполните в Codespace:

```bash
git diff -- grafana/dashboard.json
git add grafana/dashboard.json
git commit -m 'Export Grafana dashboard from Codespaces'
git push
```
