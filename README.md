# 辐课 · 公共自行车维修培训试听转化

虚构的水井公共自行车技艺教室只教授桌面模型的轮边识读与基本保养知识。招生牌、试听登记和正式训练名额由不同志愿者记录，活动馆曾把两渠道同人试听算两次，误将同名学员另一门课的记录接到新班。辐课汇集匿名招生触点与实际试听和正式报名，学习班前台取带成熟分母的渠道建议。

查询围绕自行车维修技能公开培训试听登记渠道，交付可按当前班级席位与成熟报名标签选择的培训试听建议。跨学员的试听和重复报名不得入窗，课程满额优先阻止推荐。

## 启动和复盘

需要 Python 3.11.2。以下命令在仓库根目录运行。

```sh
python3 -m app seed
python3 -m app demo
python3 -m app call mature-learning-impressions --role viewer --body '{"channel":"CH-L","at":800,"lag":60}'
python3 -m unittest
docker compose up -d --build --wait
curl http://127.0.0.1:19908/health
```

服务 HTTP 的 `POST /session` 接受 `role` 和 `password` 并发放短期令牌。以 `Authorization: Bearer` 提交到 `POST /commands/<命令>`。`GET /commands` 列出当前权限范围。演示账号为 `admin`、`operator`、`viewer`，默认密码分别为 `admin-demo`、`operator-demo`、`viewer-demo`。

## 业务命令

| 模块 | 命令 | 用途 |
|---|---|---|
| 公开维修课堂档位 | `class-admission-window` | 班级尚可纳入新人且在报名关门前时，给招生服务提供候选供给。 |
| 试听渠道说明 | `trial-channel-status` | 核对查询渠道的在用时段和课程能力，过时的试听海报不参与招生。 |
| 试听邀请匿名触点 | `mature-learning-impressions` | 按同学员和试听群次去重曝光，成熟详情点击才进入分母；跨群次保留不同观察。 |
| 试听与报名盖戳 | `attribute-trial-enrollment` | 对每个成熟点击按同课程、学员和事件窗口连接试听与报名，最多记一个正式转化。 |
| 试听建议模型版本 | `recommend-class-trial-channel` | 在实时招生条件内按成熟 CTR 和试听后报名概率进行排序，稀疏候选使用先验。 |
| 小班补贴与邻班登记 | `register-placement-fallback` | 人数可能不足开班人数时，教务登记该班剩余小班补贴次数、可接收学员的邻班及其空座数。 |
| 暂排与定班 | `tentative-class-placement`、`finalize-class-placement` | 按报名关门前签名的归因人数暂排上课地点：占住一次小班补贴留本馆，或在邻班按人头留座；凑齐人数定班后暂占如数退还，凭原班号重试不重复退还，仍可查到最初暂排地点。 |

在线算法采用培训环节时点连接、曝光级聚类计数和 Beta 平滑。有效记录、修订证据和操作回执经 SQLite WAL 持久化；命令执行和审计提交在同一事务。接口可用相应 `get-*`、`browse-*` 和 `revisions-*` 命令复核旧值与修订来源。

`fixtures/day.json` 包含虚构业务样例、操作和预期响应。第二次运行 `seed` 保留在线修订。`demo` 使用独立临时数据库并逐步输出 JSON。

容器包含 API、HTTP 网关、后台检查、SQLite 一致性备份与审计处理。默认数据库为 `data/service.sqlite3`。本地操作与容器的配置方法见 [运行手册](docs/operating.md)。项目采用 [MIT License](LICENSE)。
