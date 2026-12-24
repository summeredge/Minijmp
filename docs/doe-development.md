# DOE 开发合同

> 阶段记录：原命令与通过数只适用于文中验收版本，不是当前 Web 版复跑步骤。退役 Tk 测试可在迁移前提交 60dbc2f 查阅；现行入口和未覆盖项见[历史证据与现行复验](repository-evidence.md)。

## 当前阶段（2026-10-31）

DOE Phase 2 P2-6.5 在约定支持范围内完成。P2-6A/B 的13项已从算法、GUI及工程恢复核定；DOE Schema v5与Mixture Schema 1/2保持兼容。80项为75 implemented、2 partial、1 unknown、2 excluded；不是Minitab全产品parity。新增Schur补独立参考覆盖26个多分类DSD组合，生产统计算法未改。完整测试、限制和Git收尾见 [最终验收](../Out/p2_6_doe_function_completion/p2-6-final-acceptance.md)。下一阶段为后续版本需求与范围规划，尚未启动。

以下为各历史阶段的数据合同；其当时范围与schema说明不替代上述当前状态。

## 工作包 B：响应面扩展（schema v2）

DOE schema 升到 v2，新增 box_behnken 设计类型、edge 点类型及 ccd_fraction、block_count 字段；读取仍接受 v1，旧工程在 validate_worksheet_metadata 时升级并按实际存储设计字典核对摘要。旧版软件不能读取 v2 工程，不做双向兼容承诺。

doe_bbd.create_bbd 支持 3–7 个连续因子：每对因子 ±1、其余为 0 的边点加默认中心点（3/4 因子 3 个、5–7 因子 6 个），运行数与官方表一致；重复、seed、区组（3 因子无区组、4 因子最多 3 组、5–7 因子最多 2 组）与分类组合展开复用 DOE-0 运行合同。官方 9/10 因子表与 6 因子个别因子对覆盖两次的限制在帮助与收尾报告中写明。

doe_ccd 扩展路径支持 full/half/quarter/eighth 分数、区组与分类因子；单区组 alpha=F^(1/4)，多区组按 sqrt(F(2k+ac)/(2(F+cc))) 求正交 alpha，自定义 alpha 与之不符时拒绝。CCF 与区组、以及无法复现正交性的区组组合显式拒绝。编码仍沿用 DOE-3 的 binary64 精度合同。

doe_rsm_model.TermModel 统一编译模型项、分类参考哑变量与区组列；平方项需一阶项、交互项需两个主效应，秩亏与未知项拒绝。doe_rsm.analyze_rsm 按设计类型分派校验，逐项平方和对所有可拟合模型计算（不依赖推断），BBD 曲率以边点为外圈参考。系数推断仍要求残差自由度与正纯误差；无重复、纯误差为零或饱和时不产生 t/F/p。

doe_predict.predict_point、doe_overlay.overlay_contours 与 doe_optimize.optimize_rsm 复用同一 TermModel 与同一分析快照；预测取参考区组，分类因子按固定水平切片，优化仍为确定性多起点 L-BFGS-B，不宣称全局最优。叠加等高线的可行区域是各响应可接受范围的网格交集，不使用优化候选点代替。

| 生产入口 | 独立参考 | 验证 |
| --- | --- | --- |
| create_bbd、validate_bbd | 独立构造的成对 ±1 点表、运行数与满秩 | tests/test_doe_bbd.py |
| create_ccd 扩展路径 | 官方 alpha 三位小数、区组正交性与拒绝组合 | tests/test_doe_ccd_options.py |
| analyze_rsm 项平方和/纯误差/失拟/曲率 | 独立投影矩阵与 SciPy 分布 | tests/test_doe_rsm_diagnostics.py |
| predict_point、predict 界面 | 解析二次多项式、分类切片、区组、越界与过期快照 | tests/test_doe_predict.py、tests/test_doe_predict_gui.py |
| overlay_contours、叠加等高线 | 各响应范围交集、无交集、固定因子 | tests/test_doe_overlay.py、tests/test_doe_overlay_gui.py |
| optimize_rsm（BBD/区组/分类） | 解析凹二次最优点、分类固定水平与参考区组 | tests/test_doe_optimize.py、tests/test_doe_optimize_gui.py |

## DOE-3 中心复合设计与响应面

Box–Behnken 高维设计按 Box 与 Behnken (1960) 表 4 构造：9 因子 15 个三因子组、5 或 10 个正交区组；10 因子 10 个四因子组、2 个正交区组。默认分别为 130 与 170 次。用户提供的 Minitab 22 五种默认配置与本实现的点多重集和区组经重映射后等价，标准序不同，其他版本和设置未核实。

2026-10-28 更新：CCD 窗口可选 2–10 因子；连续因子的合法分数、区组组合仍由核心校验。高于 5 个自由连续因子的响应优化使用中心、两个对角边界和逐轴边界起点，每个起点最多 200 次求解函数评价，不保证全局最优。下方原始 DOE-3/4 范围属于历史基线。

`doe_ccd.create_ccd` 支持 2–5 个连续因子的面心 CCF（α=1）和旋转外接 CCC（α=(2^k)^(1/4)）。每次独立重复包含全部因子点和轴点；中心点数是整个设计的独立运行数。标准序、随机序、点类型、重复号、编码及实际设定值随工作表保存，DOE-0 指纹和 CCD 完整矩阵校验共同保护输入；实测与响应可后填。历史仅占位的 central_composite 元数据继续可加载，但不能作为完整 CCD 分析。

编码变换为 X=(低+高)/2+x(高−低)/2。CCD 界面中的纯整数文本按整数读取；带小数点或指数的文本先校验有限，再按 IEEE-754 binary64 舍入到最近值（最多半个 ULP，ties-to-even），原始输入文本不保存。该规则也适用于写成小数或指数形式的整数值（如 `9007199254740993.0`）；若需要保留大整数原值，应使用纯整数文本。转换后的 low/high 必须仍满足 low < high；中心点必须能在两端之间表示。不能无损转为 binary64 的纯整数端点、溢出、非零下溢，以及转换后重合的端点或中心会拒绝。这个计算机表示误差界限不是设备分辨率或工艺公差。

CCF 轴点直接使用转换后的 low/high。中心按存储端点的精确中点计算；中点为整数时保留整数，能精确表示为 binary64 时保留该浮点数，否则舍入到最近 binary64。CCC 轴点按存储端点和 binary64 alpha 的精确有理数值计算，再舍入到最近 binary64；舍入后仍须位于 low/high 之外。中心和轴点必须有限且可区分。编码列及模型矩阵保留设计定义的 0、±1、±alpha；按实际设定值反算编码与声明值相差不得超过 `1e-8` 个编码单位，超出则拒绝。纯浮点舍入造成的理论差异不超过 `2 × max_ulp / (high − low)` 个编码单位，其中 `max_ulp` 是该因子端点、中心和轴点的最大 ULP。`.dexpl` 按当前 schema v1 保存这些 int/float 值且不改变其数值；不保存原始十进制文本。创建前展示轴点实际值，CCC 越界时仍须确认工艺安全。修改轴点或编码列都会被校验拒绝。没有实现内接设计或区组。

`doe_rsm.analyze_rsm` 用 SVD 拟合完整二次模型，检查秩与条件数；使用相同设定的独立实验估计纯误差。模型推断使用残差均方，要求误差独立、同方差、正态及模型充分；纯误差方差不可辨时不提供推断。失拟检验要求有效纯误差和失拟自由度。曲率使用中心点与全因子点的均值对比，并以纯误差为分母。图形使用同一分析快照；斜线及红色表示因子点超立方体之外，轴点存在于其中部分位置，不能将整片区域误认为已实验。

| 生产入口 | 独立参考和边界 | 验证 |
| --- | --- | --- |
| create_ccd、validate_ccd | 2–5 因子点计数、轴点、矩阵秩及等半径预测方差；篡改和精度边界 | tests/test_doe_ccd.py |
| analyze_rsm | 独立解析多项式、独立矩阵和 SciPy 分布参考 | tests/test_doe_rsm.py |
| 创建、分析、绘图、保存及恢复 | 真实 Tk 和工程往返、复制、来源失效 | tests/test_doe_rsm_gui.py |

## DOE-4 响应面优化

仅校验完整的 2–5 因子 `central_composite` CCD 工作表；每次优化都从当前同一工作表快照重新调用 `analyze_rsm`，不缓存跨表或跨版本模型。响应须全部填写且为有限数值，设计矩阵仍须满秩、条件数合格。残差自由度或纯误差不可估计时，只要合法的二次点预测模型可拟合，仍可用于候选点优化；不据此产生置信区间或显著性结论。

用户逐因子定义实际水平 bounds，默认编码区间 `[-1, 1]`，可收紧或固定因子。bounds 必须能依 DOE-3 binary64 精度合同与编码水平往返，且不得越出 `[-1, 1]`；不裁切非法输入。CCC 的 `±alpha` 轴点不自动扩展为可行域。可行域只表达本次数学搜索约束，不代表经现场批准的工艺安全边界。

单响应支持最大化、最小化和目标值逼近。多响应按 Derringer–Suich 型单项期望函数 `d_i` 转为 `[0,1]`，再按用户正权重合成 `D = exp(sum(w_i * log(d_i)) / sum(w_i))`；任一正权重响应期望为零时综合期望为零。低/高阈值和目标值须有限且顺序正确，形状指数与权重须为正。权重表示响应重要性，不代表模型显著性。最大化在低阈值及以下为 0、高阈值及以上为 1；最小化方向相反；目标型在目标点为 1、区间两端为 0，目标以下使用低侧指数，目标以上使用高侧指数。

搜索在每个未固定因子的下限、中点和上限组成的确定性起点上运行 L-BFGS-B，最多 `3^5=243` 个起点，每起点设置 200 次函数评价上限；触发上限或没有收敛且通过约束复核的候选时，明确报告求解失败。每个候选独立复核编码/实际 bounds、可行性和完整二次模型预测；不裁切优化点。多响应属于非凸优化；结果是当前搜索中最佳可行候选，不宣称全局最优。若所有可行点的综合期望均为零，报告零期望/目标组合未实现；若正值低于 binary64 可表示范围，则单独标记数值下溢。快照标识包含本次完整输入数据及 DOE 元数据；报告包含因子编码与实际建议值、响应预测、阈值、各单项与综合期望、来源快照、边界和求解限制。结果只在窗口内显示，不修改 DOE 响应、实际设定或 `.dexpl` schema；保存工程后可重新打开窗口并重拟合。模型预测不等于装置真实最优，仍需现场安全审核与确认试验；不执行实验、APC 或设备写入。

| 生产入口 | 独立参考 | 边界与失败状态 | 专项验证 |
| --- | --- | --- | --- |
| 二次模型预测与解析梯度 | `40+3A−2B+4AB+5A²−1.5B²` 手算及独立梯度 | 项次顺序、低/高幅值、有限性 | `tests/test_doe_optimize.py` |
| 单响应最大/最小/目标搜索 | 解析内点、边界与非中心等值曲线 | 固定因子、不可达目标、求解失败及评价上限 | `tests/test_doe_optimize.py` |
| desirability 与加权几何平均 | 手算单响应幂次和 `exp(sum(w log d)/sum(w))` | `d=0`、阈值边界、负响应、极端数值和目标冲突 | `tests/test_doe_optimize.py` |
| 界面与工程生命周期 | 当前表对象、数据快照及重开后确定性重算 | 切表、删除、复制、工程替换及十进制实际水平 | `tests/test_doe_optimize_gui.py` |

## DOE-2 正规两水平部分因子

`doe_fractional.create_fractional` 支持 3–6 个按 A 至 F 连续编号的连续因子、正生成元及独立重复。生成元左侧为末尾派生因子，右侧仅能按因子顺序引用至少两个不同的基础因子，例如 `D=ABC`、`D=AB;E=AC`；不接受负号、循环、派生因子参与右侧、重复列或分辨度低于 III 的设计。生成的全部定义字与别名组保存在 DOE-0 元数据中，分析时重新验证它们、运行组合、生成关系和运行顺序。中心点、区组、foldover 与非正规分数设计不支持。

界面提供常见半实施、四分之一实施和自定义生成元，预览运行数、分辨度和别名。`doe_fractional_analysis.analyze_fractional` 从实际设计矩阵确定完整别名组，每组只选择一个代表列；效应为编码系数的两倍，代表整个别名组，不能视为单个物理效应。无独立重复、饱和模型或纯误差方差不可辨时不推断；有独立重复时经典 OLS 使用模型残差均方，假设模型充分且误差独立、同方差和正态。报告分别列示纯误差与失拟平方和和自由度，不将混杂效应单独宣称显著。

图形使用分析快照，主效应与交互条件均值可能混杂；效应图明确标为别名组效应。随机 seed 只生成可重现的运行顺序，不能取代实验现场的随机化、独立重复、区组安排及物理可行域判断。部分因子设计不支持曲率分析；Plackett–Burman 和部分因子响应优化尚未实现。

| 生产入口 | 独立参考和边界 | 本轮证据 |
| --- | --- | --- |
| create_fractional、validate_fractional_design | 手算定义字与 NumPy 列乘；III/IV/V、两生成元及重新签名的错误运行 | `tests/test_doe_fractional.py` |
| analyze_fractional | 手算 ±1 编码系数与纯误差，SciPy t/F 分布；独立重复、无重复及饱和模型 | `tests/test_doe_fractional_analysis.py` |
| 创建、分析及保存恢复 | Tk 工作表输入、图形和 `.dexpl` 往返 | `tests/test_doe_fractional_gui.py`；尚未覆盖全部交互边界 |

## DOE-1 当前实现

`code/doe_factorial.py:create_factorial` 接受 `two_level_full` 的
`DesignSpec`，生成 2–6 个连续因子的运行表及 DOE-0 元数据。每个独立重复
按照二进制顺序列出全部组合，第一个因子变化最快；中心点排列在所有因子点
之后。每行具有唯一标准序和 ID，再用指定的整数 seed 局部随机化全部行，
运行序独立记录。总运行数限制为 10000，中心水平不能无损表示时拒绝生成。
设定水平、可选实测列和可空响应列分别映射；不自动填补响应。

菜单“试验设计（DOE）”可创建工作表，并从来源表选择响应和模型阶次进行分析。
`doe_analysis.analyze_factorial` 对完整、平衡的因子点使用编码 −1/+1 和
`numpy.linalg.lstsq`；从截距到所选阶次依次加入完整层级项，非截距效应为
2β。含中心点时加入单独中心点偏移，按原合同禁用模型系数及整体模型的 t/F 推断。因子点纯误差平方和为每个因子组合内的
Σ(y−组合均值)²，自由度为因子点运行数减去不同组合数；重复必须是独立
实验。无中心点时，失拟平方和为模型残差平方和减纯误差平方和，自由度为
残差自由度减纯误差自由度；当前代码还输出失拟检验，该检验尚未在本次独立验证。单次全因子即使简化
模型有残差自由度，残差也可能是遗漏交互，默认不提供 t/F 推断。有独立
重复且纯误差方差可辨时，仍以模型残差均方进行经典 OLS 推断，因此需要
模型充分、误差独立同方差且正态的假设，不能据此断言失拟不存在。饱和或
数值上无法辨认纯误差方差时推断不可用。区组字段非空或响应缺失时拒绝分析。

结果表及图形使用同一分析快照；图形提供主效应、可选任意两个不同因子的
交互、效应绝对值 Pareto 及可推断时的残差图。图窗标明响应和快照，切换或
删除来源表时不会把图形绑定到另一张表。DOE-4 只适用于完整 CCD。

| 生产入口 | 独立参考 | 定义和边界 | 本轮测试 |
| --- | --- | --- | --- |
| create_factorial | itertools 组合及矩阵乘积 | 2、3、6 因子；重复与中心点 | tests/test_doe_factorial.py |
| analyze_factorial | 手工代入 2²、2³ 多项式 | ±1 编码；饱和模型无推断 | tests/test_doe_analysis.py |
| analyze_factorial | 重复观测误差 ±1：SSE=8、df=4、SE=0.5，t/F 分布用 SciPy | 独立同方差正态误差；无中心点 | tests/test_doe_analysis.py |
| analyze_factorial | 手算遗漏 AB 和 ABC：SSE 分别为 64 和 392 | 无重复，纯误差自由度为零，禁止推断 | tests/test_doe_analysis.py |
| analyze_factorial | 2² 两次重复、遗漏 AB：纯误差 SSE=8/df=4，失拟 SSE=128/df=1，残差 SSE=136/df=5 | 经典残差均方推断依赖模型充分假设；未检验失拟 | tests/test_doe_analysis.py |

## DOE-0 范围

DOE-0 提供可导入的纯数据合同、因子编码、工作表关联和工程元数据往返。它不创建 DOE 界面或一级菜单，不生成全因子/部分因子/CCD 设计矩阵，不拟合模型，也不执行响应优化。

公共入口位于 code/doe_core.py：FactorSpec、DesignSpec、RunRecord、DesignResult、ModelResult、OptimizationResult、randomized_run_order()、design_from_worksheet()、worksheet_metadata()、restore_design_result()。模块不导入 Tkinter。因子展示名和列名保留原类型；稳定因子 ID 使用 ASCII 标识符。连续因子编码以实际 low、high 定义；结果可由二进制浮点无损表示时返回 float 或 int，否则返回 Fraction，不会把不同的大整数水平悄悄编码为同一个浮点数。Fraction 可继续参与编码换算；只有能无损转为 JSON 数值的 Fraction 才能作为工作表运行值保存。

典型调用先声明定义和列映射，再从 DataFrame 读取记录；持久化时把返回的普通字典放在当前表的 doe_metadata 属性中：

    spec = DesignSpec("trial-1", (FactorSpec("A", "温度", 10, 20, "°C"),),
                      ("收率",), seed=7, design_type="two_level_full")
    columns = {
        "run_id": "运行ID", "standard_order": "标准序",
        "run_order": "运行序", "point_type": "点类型", "replicate": "重复",
        "block": None, "factors": {"A": "温度设定"},
        "measured_levels": {}, "responses": {"收率": "实测收率"},
    }
    records = design_from_worksheet(frame, spec, columns)
    table.doe_metadata = worksheet_metadata(frame, spec, columns)
    restored = restore_design_result(frame, table.doe_metadata)

DesignResult.runs 按 DataFrame 行位置排列；每条记录再分别携带 standard_order 与 run_order。dataframe 索引不会进入映射。

分类因子仅保留 factor_type="categorical" 和显式字符串水平的结构；DesignSpec 在 DOE-0 明确拒绝分类/混合水平设计。今后需单独定义类别编码、混合水平模型矩阵及其别名规则，不得把类别水平强制转成连续数值。

## 数据合同

所有版本字段当前均为 1。元数据是受控的普通字典、列表、字符串、整数、有限浮点数和空值，可用 JSON 序列化器的 allow_nan=False 检查。未知字段或版本拒绝加载。schema 没有外部命令、认证或连接串字段，并拒绝绝对路径及非安全 run_id 格式；由于因子/响应名称、映射列名和 run_id 必须参与关联，调用方必须使用非敏感标签和不含个人信息的 opaque ID，通用代码无法判定任意用户字符串是否为 PII。原始 X/Y 值和未映射列名不写入 DOE 元数据。现存 .dexpl 的 pickle 信任边界没有扩大。

    FactorSpec (schema_version=1)
      factor_id, name, unit, factor_type
      continuous: low, high
      categorical: levels (仅预留，不可用于 DOE-0 DesignSpec)

    DesignSpec (schema_version=1)
      schema_version, design_id, design_type, factors, response_names, seed
      design_type: two_level_full | two_level_fractional
                   | central_composite | unspecified
      generators, defining_relations, aliases (仅接受 D=AB 形式的关系标识)
      ccd_alpha, ccd_center_points, ccd_axial_points

    RunRecord (schema_version=1)
      run_id, standard_order, run_order, point_type
      replicate, block, settings, measured_levels, responses

    DesignResult / ModelResult / OptimizationResult (schema_version=1)

    DOE worksheet metadata
      schema_version, design
      column_map: run_id/order/type/replicate/block/factor/measured/response 列标签
      worksheet: schema_version, row_count, column_fingerprint, run_id -> iloc 行映射
                 设计输入摘要（不保存 X、Y 原值）

point_type 目前只接受 factorial、center、axial。轴点记录必须声明 ccd_alpha，且 ccd_axial_points 与轴点行数相同；若声明 ccd_center_points，也须与中心点行数一致。轴点的实际设定值可超出 low/high，但 DOE-0 不根据 CCD alpha 计算它们；FactorSpec 的编码换算只覆盖 [-1, +1]。standard_order 和 run_order 必须分别为 1 到运行数的排列；randomized_run_order(ids, seed) 使用局部随机数生成器，可按同一 Python 运行时重现顺序，保存的运行顺序仍以工作表列为准。run_id 必须唯一且为安全字符串标识符或整数；replicate 表示独立安排的实验重复，不能把同一行的重复测量或连续在线采样自动视为独立重复。block、设定水平、可选实测水平和一个或多个可空响应分别保存。设定值不会替代实测值，响应不会自动填补。

DesignSpec.design_type 是设计级受控字段，取值为 two_level_full、two_level_fractional、central_composite 或 unspecified；Python 构造时默认明确为 unspecified。它与 RunRecord.point_type 的单行类型标记彼此独立。DOE-0 不从生成元、点类型或运行数推断 design_type；缺失或未知 design_type 的 DOE schema v1 元数据拒绝加载。该字段由 DesignSpec.to_dict/from_dict 往返，并进入输入 SHA-256 摘要，修改已保存类型会使元数据验证失败。

工作表通过 iloc 行位置和独立 run_id 列关联，不使用 DataFrame 索引作为主键；因此非连续索引和重复索引不影响映射。列名按原类型显式映射，列顺序/列数由 column_fingerprint 校验，映射列标签及运行 ID、顺序、区组和设定水平纳入输入摘要。重命名、删除、重排列或修改这些设计字段都会使映射失效并明确报错。实测水平和响应是观察值，不进入摘要，可在实验后填入或修正；目标设定值不会替代实测值。SHA-256 摘要只用于发现数据或映射变化，不是匿名化机制；低基数设定可能被枚举还原，不应把摘要当作隐私保护。

DOE 结构经 Worksheets.saveMeta/loadMeta 写入每张表既有的可选 doe 元数据段；.dexpl 外层格式及非 DOE 工作表不变。旧工程缺少 doe 时沿用原加载行为。坏元数据或未知版本导致工程加载失败时，现有工作簿保持不变；不会静默丢弃 DOE 映射。copySheet() 会复制并重新验证该表的 DOE 元数据。

## 后续阶段边界

- **DOE-1**：两水平全因子生成和分析；不包含部分因子或区组控制。继续完善独立参考、界面和异常路径验收。
- **后续阶段**：另行定义部分因子与别名、独立纯误差和失拟；区分独立实验重复和同一次运行的重复采样。
- **DOE-3**：生成并验证 CCD/响应面设计的 alpha、中心点、轴点与旋转性口径。
- **DOE-4**：基于有验证的模型执行响应优化，并报告可行域、预测值与限制。

ModelResult 和 OptimizationResult 当前只是冻结的数据合同，不含估计、检验或搜索逻辑。饱和模型要求 inference_status="unavailable_saturated"，且 t/p/F 字段为空；独立误差自由度不会使 DOE-0 合同允许在零残差自由度时填入这些推断值。

## 验证资料

2026-10-28 Review 修复：响应面纯误差按连续与分类水平及区组分组；失拟平方和仅允许浮点误差范围内的负值归零，较大违反直接报错。含区组的中心点与外圈点原始均值差未调整区组效应，不给曲率 F/p。优化等高线使用优化结果参考区组。具体独立参考、验证和 9/10 因子 BBD 未完成的范围见 `docs/doe-minitab/work-package-b-closeout.md`。

tests/fixtures/doe_2x2_reference.json 固定了四个编码组合的解析响应。由 Y=50+3A-2B+4AB 直接代入得到 53、41、51、55；按高水平与低水平响应均值差，以及 AB 符号对比除以 2，独立得到效应 A=6、B=-4、AB=8。该夹具和测试不调用 DOE 生成或分析函数，因此只验证参考资料本身，不能证明 DOE-1 分析器已实现。饱和 2^2 四运行模型的残差自由度为零，不能据此宣称残差 p/F/t 推断通过。

最终执行的命令和实际结果记录在项目工作记忆 .agent-memory/MEMORY.md 及当日日志；测试数量以该记录为准。
