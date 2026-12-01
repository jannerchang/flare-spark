# Spark 服务页：Flare Orbit 适配

适用于当前双 Spark 和 sparkDash `791a0837` 的本地定制版。服务页 ID 是 `glm53-flare-dual`，Orbit 持久组是 `glm53-flash`。两端 agent 的输出格式变更时先测试；查不到 peer 不等于已停止。

- `glm53-flare-dual.sh` 安装到 head 的 `~/.local/bin/`（保留历史文件名，直接执行，不用 `bash` 解释它）。`status` 退出码：0 = 双 rank 在同一实例且 API 模型名正确；3 = 已停止；其他 = 未知或未就绪。
- `services.patch` 的基准目录是 head 用户的 HOME；升级工作台前先 `patch --dry-run -p1` 检查。它更新 `spark-model` 的活动判定和限定模型停止、sparkDash 状态探针和共享端口上的服务标签。不要复制整个 `spark-model` 到仓库（现场文件可能含本机凭据）。
- `register-orbit.py` 在 head 用户身份下运行，合并 sparkDash 的启动器注册并创建两个调用 `spark-model` 的按钮脚本。模型切换锁与消费者租约仍由 `spark-model` 管理。
- 重新部署 sparkDash 时需要保留上述改动、使用更新后的面板构建 `dist`，再仅重载 sparkDash。不要重启 Flare 来刷新页面。

只读验收：head 上执行 `~/.local/bin/glm53-flare-dual.sh status`；核对 `/runtime/models`、服务页 `/api/models` 的 `active_profile` 及 sparkDash 的 `/api/sparks/spark-696e/llm-launchers?status=1`。停止/冷启动演练需另约维护窗口。
