# Astroinn 的技术博客

用 Jekyll 和 Chirpy 搭建的个人博客，记录编程、网络、服务器运维和实际排障过程。

- [主站 · 202252.xyz](https://202252.xyz/)
- [GitHub Pages · astroinn.github.io](https://astroinn.github.io/)

## 本地预览

安装 Ruby 3.3 和 Bundler，然后在本地仓库根目录运行：

```bash
bundle install
bundle exec jekyll serve --livereload
```

浏览器打开 `http://127.0.0.1:4000/`。文章放在 [`_posts/`](./_posts)，文件名使用 `YYYY-MM-DD-文章标题.md`，站点配置在 [`_config.yml`](./_config.yml)。

## 发布与部署

推送文章到 `main`，GitHub Actions 会构建并检查两套站点。GitHub Pages 由独立工作流发布，自托管站点则从 `server-site` 分支取构建好的网页，并在收到签名 Webhook 后更新。

新服务器在部署目录放好 `compose.yaml` 和配置好的 `.env`，执行 `docker compose up -d` 即可启动并自动同步首版。创建 `.env`、配置反代和回滚的步骤见 [部署说明](./deploy/README.md)。
