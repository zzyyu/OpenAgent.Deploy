# OpenAgent 国内部署

[![镜像同步](https://github.com/zzyyu/OpenAgent.Deploy/actions/workflows/deploy-images.yml/badge.svg)](https://github.com/zzyyu/OpenAgent.Deploy/actions/workflows/deploy-images.yml)

为 [OpenAgent](https://github.com/philfanzhou/OpenAgent) 和 [OpenAgent.Chat](https://github.com/philfanzhou/OpenAgent.Chat) 提供社区维护的 Linux AMD64 开发测试部署配置。三个业务镜像通过阿里云成都 ACR 公开分发。镜像来自上游 GHCR，仓库只同步已发布的运行镜像，不重新构建或执行它们。

## 下载镜像

从 `0.4.0-rc.1` 开始同步。先在 [Actions](https://github.com/zzyyu/OpenAgent.Deploy/actions/workflows/deploy-images.yml) 查看最近一次发布结果。下面的命令匿名拉取各组件的最新正式版。

```sh
registry=crpi-9lrelt9wwc6e2nch.cn-chengdu.personal.cr.aliyuncs.com/zzyyu-openagent
docker pull "$registry/openagent-engine:latest"
docker pull "$registry/openagent-router:latest"
docker pull "$registry/openagent.chat:latest"
```

## 使用上游部署包

1. 下载并校验 [OpenAgent 最新正式版部署包](https://github.com/philfanzhou/OpenAgent/releases/latest)。按[上游部署说明](https://github.com/philfanzhou/OpenAgent/blob/main/docs/operations/deployment.md)运行 `scripts/deploy.sh init`，配置各服务的环境文件、网络、基础设施和 Nginx。
2. 将 [compose.acr.yml](compose.acr.yml) 放到部署包的 `deploy/openagent/` 目录，与原有 `docker-compose.yml` 并列。此文件仅覆盖三个镜像地址，不能单独运行。
3. 在该目录检查最终镜像地址并拉取。确认已有数据备份和所需依赖就绪后执行最后一行启动业务容器。

```sh
cd deploy/openagent
docker compose -f docker-compose.yml -f compose.acr.yml config --images
docker compose -f docker-compose.yml -f compose.acr.yml pull
docker compose -f docker-compose.yml -f compose.acr.yml up -d --no-build --pull never --wait
```

上游 `scripts/deploy.sh` 不会加载此覆盖文件。使用 ACR 时，后续管理业务容器也请带上这两个 `-f` 参数。镜像同步不会自动更新正在运行的容器。

三个镜像默认使用各自的 `latest`。要固定版本，可在 `deploy/openagent/.env` 中设置以下变量（不带 v）。Engine 与 Router 共用平台版本，Chat 独立发布，升级前请按部署包的 `RELEASE.md` 核对 Chat 摘要。删除或清空相应变量即可恢复跟随 `latest`。

```dotenv
OPENAGENT_VERSION=0.4.0
OPENAGENT_CHAT_VERSION=0.4.0
```

## 发布与校验

- 每 15 分钟检查一次（每小时第 7、22、37、52 分钟），查询两个上游项目的 GitHub Releases，按各自发布记录处理从首批版本起的正式版和预发布版。手动运行时可以选中 `check_only` 只检查来源。
- 版本标签内容不一致时停止覆盖。只有上游 `latest` 指向同步范围内已发布的正式版时才跟随更新。仅有预发布版时请用版本号。
- [images.json](images.json) 固定首批运行镜像的 SHA-256。按 Linux AMD64 清单摘要复制，不复制顶层索引中的构建证明。核验时应比对平台清单，完整索引和证明保留在上游。
- 新镜像推送后匿名读取 ACR 清单和配置。已有镜像摘要一致时跳过传输。运行结果见各次任务的 Summary。
- 维护者在 GitHub Actions Secrets 中配置 `ACR_USERNAME`、`ACR_PASSWORD`。建议仅授予三个仓库的读写权限。工作流只在本仓库 main 分支定时或手动运行，不对外部 PR 提供凭据。
- [GitHub 定时任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)可能延迟。公开仓库连续 60 天无活动时，需在 Actions 中重新开启定时任务。[ACR 个人版](https://help.aliyun.com/zh/acr/user-guide/create-a-container-registry-personal-edition-instance)仅供开发测试，使用共享带宽。

## 上游许可

保留 [OpenAgent](licenses/OpenAgent.LICENSE) 和 [OpenAgent.Chat](licenses/OpenAgent.Chat.LICENSE) 的 MIT 许可及版权声明。镜像内的第三方组件适用各自的许可。此仓库由社区维护。
