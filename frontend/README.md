# 问迹前端

使用 Vue 3、Vite 和 Axios。需要 Node.js 20.19+ 或 22.12+（Node.js 22 LTS 及以上版本推荐），以及 npm。

## 本地启动

在 `frontend/` 目录执行：

```sh
npm ci
npm run dev
```

打开 Vite 显示的本地地址，默认是 `http://localhost:5173`。

离线预览可运行 `npm run dev:fixture` 后打开 `http://127.0.0.1:5174`。使用任意用户名和密码登录。模拟数据保存在内存中，重启恢复为初始演示数据。

## 连接后端

开发服务将 `/api/v1` 请求转发到后端。需要异机联调时，将 `.env.example` 复制为 `.env.local`，把 `WENJI_API_TARGET` 改成队友提供的服务地址，例如 `http://192.168.1.20:5000`，然后重启 Vite。地址填到端口为止，转发时会保留 `/api/v1` 路径。

`src/api/api.js` 来自队友提供的接口对接资料，封装 Axios、会话错误和写请求使用的 CSRF 令牌。页面直接使用其中的 `wenjiApi`。

联调服务使用自签名 HTTPS 证书时，将后端提供的证书放在本地，并在启动 Vite 前设置 Node.js 的额外可信证书。例如在 PowerShell 中执行：

```powershell
$env:NODE_EXTRA_CA_CERTS = (Resolve-Path '.\wenji-5000.pem').Path
npm run dev
```

将 `WENJI_API_TARGET` 设为后端的 HTTPS 地址。实际地址、证书和凭据保存在本地配置中。可打开 `/api/v1/health` 检查 Vite 代理。

## 页面入口

- `/login` 和 `/register` 用于登录及注册。
- `/prompts` 展示提示词列表，`/prompts/:id` 展示正文、历史版本和关联生成记录。
- `/records` 和 `/records/:id` 展示生成记录列表及详情。
- `/stats` 和 `/settings` 提供数据统计与 AI 模型管理。

## 构建

```sh
npm run build
```
