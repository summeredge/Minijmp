# 确认缺陷与整改次序

## 分类和去重原则

每一项详细缺陷的**编号、优先级、模块、文件与行号、具体问题、触发条件、实际/预期、复现、影响、证据、置信度、最小修复方向**见对应分册。本页为全局缺陷索引和整改批次，不重复书写 13 字段正文。独立审查发现同一问题时只计一次：ARCH-01 经 UI 实机复现仍计架构；F2 和分段读取问题只计 UI-01/UI-03；Excel 导入混型只计 DATA-05，STA-04 与 B-08 是保留原始类型时不同统计生产入口的独立问题，不重复计导入缺陷。大偏置的数值失败来自多个不同计算路径，不宜在没有独立回归证据时假定一个修复可全部关闭。

## 优先级顺序（仅建议，未实施）

1. **先保数据。** DATA-07、UI-01、UI-02、DATA-01/02/03/04/05/06/08：合法粘贴后能保存工程；无变化确认不写入；分段/选区绝不得触碰不可见旧选区；计算状态、整数精度和类型身份、索引与新列防覆盖必须有可复验契约。平移/算术后的保存/重开也要比对原始工作表和历史。
2. **修正统计判断。** B-03/04/05 的误/漏报警及控制常数先复核；STA-01/03、B-01/02/06 的数值条件化（真实工作区结果）；STA-02/04/05、B-08 的缺失、分组和退化拟合。保留普通尺度和正常样本结果，不以全局容差或强制类型转换掩盖反例。
3. **跨结果与事务。** ARCH-01、ARCH-02，失败/取消不应提交任何模型元数据，活动结果来源必须按真实身份而非陈旧表名解析。保存重开后用相反方向、同名表和失效对象重复验证。
4. **重要流程和一般问题。** 所有 P2 按复现和实际用户频率修复，尤其极窄高缩放菜单、普通导入被高级配置污染、已登记不可持久化图表反馈、边界统计和导出截断。P3 局部评估，记录可接受事项。发布链的 DLL 检查与失败时日志方案保持最小修改；不改变打包架构。
5. **回归与定型。** 经用户确认后才进入修复阶段。每一确认缺陷先保留反例，修复时补独立预期及真实入口测试；数据与统计 P1 不可只依据测试数量关闭；最后按发行链执行安全范围回归与真实 Windows 候选明确验收，不在本轮创建 Tag/Release。


## 全局索引

确认缺陷 52 项：P0 0、P1 25、P2 19、P3 8。STA-10 归统计，不另计测试。

| 编号 | 级别 | 确认问题 | 详细证据 |
|---|---|---|---|
| ARCH-01 | P1 | 工作表改名后，当前图形和预测目标仍指向旧名 | [architecture-review.md](architecture-review.md) |
| ARCH-02 | P1 | 二元响应分析报错后，下一次预测的模型阶次已经改变 | [architecture-review.md](architecture-review.md) |
| B-01 | P1 | 过程能力：平移数据与规格后，Cpk 跨过 1 | [statistics-b.md](statistics-b.md) |
| B-02 | P1 | DOE：响应量级和偏移改变推断，甚至使响应面优化推荐漂移 | [statistics-b.md](statistics-b.md) |
| B-03 | P1 | P、NP、U 控制图：恰好等于中心线的九点被判同侧 | [statistics-b.md](statistics-b.md) |
| B-04 | P1 | Xbar-R/S：零组内波动时跳过判异，却声称未发现异常 | [statistics-b.md](statistics-b.md) |
| B-05 | P1 | Xbar-R / MR：样本量 21 的极差常数超出表精度，已造成漏报 | [statistics-b.md](statistics-b.md) |
| B-06 | P1 | 静态田口：望目Ⅱ的标准差与 S/N 受无关基线影响 | [statistics-b.md](statistics-b.md) |
| B-08 | P1 | 子组标识：布尔 True 与数值 1 被无提示合组 | [statistics-b.md](statistics-b.md) |
| DATA-01 | P1 | 列公式值与有效状态脱节 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-02 | P1 | 文本转整数经过浮点中间值，合法标识符末位改变 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-03 | P1 | 默认数值清理破坏有效科学计数法 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-04 | P1 | “复制/生成新列”在目标同名时改写已有列 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-05 | P1 | Excel 混合列在进入统计前就丢失布尔/数值类型 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-06 | P1 | 列类型自动提升到浮点，连未选中的整数也被改动 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-07 | P1 | 新建表粘贴普通数值后，以及部分 Excel 导入后，工程无法保存 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-08 | P1 | 粘贴单列表头时无提示重置了整表业务索引 | [data-integrity-review.md](data-integrity-review.md) |
| STA-01 | P1 | 大基线微差导致中心矩、显著性和 PCA 选维错误 | [statistics-a.md](statistics-a.md) |
| STA-02 | P1 | PCA 把时间列的 NaT 当有效观测 | [statistics-a.md](statistics-a.md) |
| STA-03 | P1 | 完整 OLS/WLS 的预测均值置信区间和诊断量因消减失真 | [statistics-a.md](statistics-a.md) |
| STA-04 | P1 | 混合类型分组在 ANOVA 与分类回归中合并 | [statistics-a.md](statistics-a.md) |
| STA-05 | P1 | 退化分布模型被列为成功候选并获得权重 1 | [statistics-a.md](statistics-a.md) |
| STA-10 | P1 | 单比率检验 Blaker 精确法漏计另一侧并列事件，可改变显著性判断 | [test-quality-review.md](test-quality-review.md) |
| UI-01 | P1 | 数据表 F2 未输入却清空原值 | [ui-ux-review.md](ui-ux-review.md) |
| UI-02 | P1 | 手动切换行范围后 Delete 清空不可见的上一段数据 | [ui-ux-review.md](ui-ux-review.md) |
| ARCH-03 | P2 | 高级导入遗留的列名使下一份普通 CSV 无法预览或导入 | [architecture-review.md](architecture-review.md) |
| ARCH-04 | P2 | 大型 PCA 结果已登记，直到保存整个工程才发现结果不能归档 | [architecture-review.md](architecture-review.md) |
| ARCH-05 | P2 | 同会话三维图重新选中后失去旋转能力 | [architecture-review.md](architecture-review.md) |
| B-07 | P2 | 过程能力：三点样本的正态 AD 以负临界值断言拒绝 | [statistics-b.md](statistics-b.md) |
| B-09 | P2 | 交叉量具 R&R：EMP 已池化却显示完整模型的误差自由度 | [statistics-b.md](statistics-b.md) |
| B-10 | P2 | I/MR：非法跨度可能被换成 2，也可能抛出 KeyError | [statistics-b.md](statistics-b.md) |
| B-11 | P2 | 交叉量具 R&R：缺失零件标识因缺失表示不同而异常退出 | [statistics-b.md](statistics-b.md) |
| B-12 | P2 | 中位数控制图：按标识分组会绕过完整观测要求 | [statistics-b.md](statistics-b.md) |
| DATA-09 | P2 | 两个合并入口对筛选范围的处理相反，未标明 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-10 | P2 | 布尔列插入空行后失去类型约束 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-11 | P2 | CSV 样本之外的 NUL 导致文本被静默截断 | [data-integrity-review.md](data-integrity-review.md) |
| DATA-12 | P2 | XLSX 超长文本导出被截断，桌面接口仍按成功返回 | [data-integrity-review.md](data-integrity-review.md) |
| RT-01 | P2 | 日志不可写会阻断桌面入口 | [runtime-review.md](runtime-review.md) |
| STA-06 | P2 | 极端但有限样本下正态似然计算中断 | [statistics-a.md](statistics-a.md) |
| STA-07 | P2 | 默认正态性检验未处理零样本及两点退化 | [statistics-a.md](statistics-a.md) |
| STA-08 | P2 | 二项及泊松概率图把非整数阈值静默截成整数 | [statistics-a.md](statistics-a.md) |
| STA-09 | P2 | 二项分布返回了大于 1 的附加概率字段 | [statistics-a.md](statistics-a.md) |
| UI-03 | P2 | 第二段键盘进入编辑取错原值 | [ui-ux-review.md](ui-ux-review.md) |
| UI-04 | P2 | 极窄高缩放下四个顶级菜单弹到窗口上方 | [ui-ux-review.md](ui-ux-review.md) |
| ARCH-06 | P3 | 过程能力分析取消时显示另一项业务名称 | [architecture-review.md](architecture-review.md) |
| ARCH-07 | P3 | 仅剩布局快照时，清除图形兼容接口抛异常 | [architecture-review.md](architecture-review.md) |
| ARCH-08 | P3 | 删除结果和打开其他工程未释放末次图件会话缓存 | [architecture-review.md](architecture-review.md) |
| RT-02 | P3 | 独立 ZIP 校验无法区分空的关键 DLL 与可用文件 | [runtime-review.md](runtime-review.md) |
| TQ-01 | P3 | Tk 子组过程能力对话框仍锁定旧 AST | [test-quality-review.md](test-quality-review.md) |
| TQ-02 | P3 | 单比率回归断言要求 Sterne 结果逐位等于旧求和实现 | [test-quality-review.md](test-quality-review.md) |
| UI-05 | P3 | 键盘从菜单打开 PCA 后 Esc 丢失返回焦点 | [ui-ux-review.md](ui-ux-review.md) |
| UI-06 | P3 | 编辑状态下行末 Tab 不跨行 | [ui-ux-review.md](ui-ux-review.md) |
