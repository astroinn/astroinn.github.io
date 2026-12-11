# 博客部署

推送 `main` 后，Actions 构建并发布静态文件到 `server-site`，然后向 `https://202252.xyz/_deploy/blog` 发送签名通知。Compose 中的 `deploy` 容器验签、下载归档并更新 `data/current`，`blog` 容器用 Nginx 读取该目录提供网页。

## 安装

一键脚本需要 Docker Compose 2.28.0 或更新版本，服务器需要能访问 GitHub 和 Docker Hub。将 `compose.yaml`、`deploy.py` 和 `bootstrap.sh` 放到同一个目录，例如 `/opt/astroinn-blog`。已有服务器可复用发布目录和密钥。

在这个目录中创建权限为 `600` 的 `.env`，设置 `BLOG_WEBHOOK_KEY`。迁移现有站点时复用旧密钥，新密钥则需要同步到 GitHub Actions Secret。配好后执行一条命令：

```bash
sudo bash /opt/astroinn-blog/bootstrap.sh
```

脚本会初始化数据目录、启动部署容器、同步 `server-site` 的最新成品，再启动 Nginx 并等待首页健康检查通过。同步失败或容器未就绪时，命令会返回错误。可在修复后直接重跑，已有发布目录会保留。

脚本完成后，即可在新服务器本机验证首页。公网访问和自动更新还需要域名解析与 HTTPS 反代。在 1Panel 将首页代理到 `127.0.0.1:8080`，Webhook 使用以下路由：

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
