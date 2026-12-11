# 博客部署

推送 `main` 后，Actions 构建并发布静态文件到 `server-site`，然后向 `https://202252.xyz/_deploy/blog` 发送签名通知。Compose 中的 `deploy` 容器验签、下载归档并更新 `data/current`，`blog` 容器用 Nginx 读取该目录提供网页。

## 安装

需要 Docker Compose 2.23.1 或更新版本，服务器需要能访问 GitHub 和 Docker Hub。将 `compose.yaml` 和 `.env.example` 放到部署目录，例如 `/opt/astroinn-blog`。在该目录执行：

```bash
test -e .env || install -m 600 .env.example .env
```

在 `.env` 中填写与 GitHub Actions Secret 相同的 `BLOG_WEBHOOK_KEY`，再启动容器。迁移现有站点时可复用旧密钥和数据目录。

`BLOG_REPO` 指定产物仓库，默认是 `astroinn/astroinn.github.io`。如果部署另一个项目，将它改为该项目的 `所有者/仓库名`，并确保该仓库已有 `server-site` 产物分支。

```bash
docker compose up -d
```

部署容器会在每次启动时同步一次 `server-site`，首次同步完成后 Nginx 会自动启动。之后由 Webhook 触发更新。若已有可用网页而启动同步失败，继续使用现有版本。可用 `docker compose ps` 检查两个容器的健康状态。

如果只修改了 `compose.yaml` 里的内联部署代码，执行 `docker compose up -d --force-recreate deploy` 让部署容器读取新版配置。

公网访问和自动更新还需要域名解析与 HTTPS 反代。在 1Panel 将首页代理到 `127.0.0.1:8080`，Webhook 使用以下路由：

```nginx
location = /_deploy/blog {
    limit_except POST { deny all; }
    client_max_body_size 1k;
    client_body_timeout 5s;
    proxy_connect_timeout 3s;
    proxy_read_timeout 90s;
    proxy_pass http://127.0.0.1:8097;
}
```

## 验证和恢复

首页返回 `200`，未签名的 Webhook 请求返回 `403`，Actions 的有效通知返回 `204`。可用 `docker compose logs --tail=50 deploy` 查看日志。手动同步最新版本：

```bash
docker compose exec -T deploy python3 -B /deploy.py sync
```

需要回滚时，先停止 Webhook，切回 `data/previous`，避免新通知覆盖回滚结果：

```bash
docker compose stop deploy
(
    cd data || exit 1
    test -L previous && test -s previous/index.html || exit 1
    ln -sfn "$(readlink previous)" current.rollback
    mv -Tf current.rollback current
)
```

修复后执行 `docker compose start deploy`，再重跑 [部署工作流](../.github/workflows/server-deploy.yml)。
