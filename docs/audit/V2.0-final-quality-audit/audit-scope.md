# 审查范围及基线

## 固定代码状态

- 仓库： https://github.com/summeredge/Minijmp
- 本地： `%USERPROFILE%\Documents\Minijmp`（审查机）
- 分支：`main`
- HEAD：`77e43d215f673e1a90b2cbecf147c1b2f1de0c96`
- 2026-12-13 13:24（UTC+8）初始 `git status --porcelain=v1` 输出为空；本地 `refs/remotes/origin/main` 与 HEAD 相同。
- GitHub compare API 独立核对基线与远端 main：identical，ahead_by=0，behind_by=0。未执行 fetch、checkout 或修改索引。
- 近期提交：77e43d2 文档；ceac0ed 启动画面 S 图标；c05c067 候选构建仅手动触发；0f13b50 五组图形增强；8d16163 散点趋势线及 V2 启动。

## 审查对象与边界

以 V2.0 当前实现及设计目标为准，不进行 V1.5 功能清单对标，不接受历史审查自评为本轮证据。仅针对授权项目及隔离合成数据；真实 PI、公司 DLP、Defender、办公环境与用户工作表未经授权不访问。只读源码、配置、测试、Git；报告是唯一允许新增的项目文档。不进行修复、正式发布构建、提交、推送、Tag、Release 或分支操作。

资料依据：AGENTS.md、CODING_STANDARDS.md、PACKAGING.md、README.md、web-ui/DESIGN.md、docs/web-ui-migration.md、docs/CHANGELOG_DEV.md 及 docs/reviews 的历史修复/验收记录。只把历史记录当作线索，当前基线实测独立列证。

## 任务分配

六个原生 GPT-6.3 Astra Ultra 审查子代理，主审统一汇总和复核关键证据。统计 A（描述、分布、检验、ANOVA、回归、多变量）、统计 B（DOE、SPC、过程能力、MSA）；数据与工程；Review（全部业务链路与 UI/UX）；架构与桥接；Windows/测试体系。以当前实际可达入口为依据，不能用源代码检查替代真实运行结果，不能用既有测试通过代替独立数值验证。

### 证据约定

- **真实缺陷**：代码路径、输入/输出或复现实测足以确认；列出影响范围与置信度。
- **潜在风险**：尚未复现或缺运行证据，单独标记并说明所缺条件。
- **设计取舍**：与现有产品契约一致，允许保留。
- **可选优化**：不影响正确性或正常使用，不列为必须修复。
- 测试记录须具备可复核输入、预期、实际、容差（数值验证）或实际入口/操作/结果（UI），并区分已检查、已验证、未验证。
- 历史报告和现有测试是线索，不等同新基线复验；汇总覆盖矩阵及最终结论见 README.md、validation-results.md 和 findings.md。
