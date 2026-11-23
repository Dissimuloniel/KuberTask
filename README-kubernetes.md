# Kubernetes: библиотека (учебное задание)
Ресурсы: `Deployment/library-app`, `StatefulSet/library-postgres`, два Service для PostgreSQL (обычный и headless), `Service/library-app`, `Secret/library-db-secret`, PVC, создаваемый через `volumeClaimTemplates` StatefulSet.

## Подготовка
1. Установить `kubectl` и настроить доступ к **выданному** кластеру через личный kubeconfig. Не публиковать kubeconfig: он содержит закрытый ключ и токен. После публикации перевыпустить доступ.
2. Проверить `kubectl config current-context`, `kubectl get ns`, `kubectl auth can-i create statefulsets -n <namespace>`, `kubectl get storageclass`. Выбрать разрешённый преподавателем namespace и выполнять дальнейшие команды с `-n <namespace>` (либо установить namespace в контексте).
3. Собрать и опубликовать образ: `docker build -t <registry>/<user>/library-app:1.0 .` и `docker push <registry>/<user>/library-app:1.0`. В `app.yaml` заменить `REPLACE_WITH_YOUR_IMAGE:1.0` на реальное имя образа. Если registry приватный, потребуется `imagePullSecret`.
4. Создать `library-db-secret` в том же namespace, что и ресурсы. Он должен иметь ключи `password` и `database-url`; пример URL: `postgresql+psycopg://postgres:<URL_ENCODED_PASSWORD>@library-postgres:5432/library_db`. Не сохранять пароль в Git и не использовать пароль из локального `.env` без смены.

## Развёртывание
```powershell
kubectl apply -n <namespace> -f k8s/postgres.yaml
kubectl rollout status -n <namespace> statefulset/library-postgres --timeout=180s
kubectl apply -n <namespace> -f k8s/app.yaml
kubectl rollout status -n <namespace> deployment/library-app --timeout=180s
kubectl port-forward -n <namespace> service/library-app 8000:8000
```
После `port-forward` открыть http://localhost:8000/ и http://localhost:8000/docs. Если локальный порт 8000 занят Docker Compose, остановить Compose или использовать `8001:8000`.

## Проверка по заданию
```powershell
kubectl get pods,svc,pvc -n <namespace>
kubectl get endpointslices -n <namespace> -l kubernetes.io/service-name=library-app
kubectl get endpointslices -n <namespace> -l kubernetes.io/service-name=library-postgres
kubectl logs -n <namespace> deployment/library-app
kubectl logs -n <namespace> statefulset/library-postgres
```
1. Через UI добавить тестовую книгу, убедиться, что она видна после обновления страницы.
2. Проверить, что Pod `library-app` Ready, Service `library-app` выбирает его, а `library-postgres` выбирает Pod `library-postgres-0`.
3. Убедиться, что PVC `postgres-data-library-postgres-0` имеет статус `Bound`.
4. Пересоздать только Pod БД: `kubectl delete pod -n <namespace> library-postgres-0`. Дождаться восстановления: `kubectl rollout status -n <namespace> statefulset/library-postgres --timeout=180s`. После восстановления проверить, что тестовая книга сохранилась.
5. Не удалять PVC при проверке. Удаление PVC/тома может привести к потере данных.
Если PVC остаётся `Pending`, проверьте `kubectl describe pvc -n <namespace> postgres-data-library-postgres-0` и `kubectl get storageclass`. В учебном кластере может отсутствовать доступный StorageClass или быть квота — потребуется уточнение у преподавателя.

## Диагностика
- `ImagePullBackOff`: недоступен образ/registry.
- `CreateContainerConfigError`: отсутствует Secret или его ключи.
- `Pending`: проблемы с PVC, квотами или ресурсами.
- `CrashLoopBackOff`: проверить `kubectl logs -n <namespace> <pod> --previous`.
- `Forbidden`: недостаточно прав в namespace.
