# 素材来源、可追溯性与授权说明（Provenance & License）

## 1. 来源说明

| 资产 | 位置 | 来源与创作方式 | 第三方内容 |
| --- | --- | --- | --- |
| 原始委托题面（含三轮需求演进） | `01_task_and_materials/brief.md` | 按客户广告投放复盘业务委托结构原创整理，渠道名称仅作为公开商业平台名指称 | 无第三方受版权保护文本 |
| 参考线框图 | `01_task_and_materials/reference_wireframe.svg` | 作者原创手绘 SVG 布局线框 | 无 |
| 合成数据集 | `01_task_and_materials/inputs/*.json` | 由 `01_task_and_materials/generate_seed.py` 使用 Python 标准库 `random.Random(202612162)` 本地确定性生成，全部为虚构指标与虚构多触点旅程 | **不含任何真实生产数据、个人隐私、客户名单或有效凭证**；无外部爬取数据 |
| 参考成品全部代码与样式 | `02_reference_solution/` | 100% 原创手写 HTML / CSS / JavaScript / SVG 几何图形，零外部依赖、零第三方 JS 库、零外部字体、零外部图片 | 无第三方开源代码引入 |
| 评分脚本与验证脚本 | `03_acceptance_rubric/`、`tools/`、`verify_uniqueness.py` | 100% 原创 Python + Playwright（仅使用工具本身做验证，不打包分发 Playwright） | 无 |

## 2. 合规性保证

1. **无真实生产数据**：渠道名称（巨量千川、腾讯广告、小红书、百度营销、Google Ads、Meta Ads）为公开市场常见广告平台名称，仅用于行业场景仿真；所有消耗、点击、转化、收入、素材 CTR、客户旅程均为合成数据，与任何真实企业账户无关。
2. **无隐私与凭证**：题包中不含任何 Cookie、Token、API Key、真实用户 ID、手机号、邮箱或设备标识。
3. **无第三方版权素材**：页面所有图表（柱状图、折线趋势图、7×24 热力图、Sparkline）均由代码动态生成 SVG `<rect>` / `<polyline>` / `<circle>` 等元素；图标使用 Unicode 基础几何符号或纯 CSS 绘制。
4. **授权范围完整**：作者对本题全部原创代码、数据生成脚本、合成数据、文案、SVG 图形与 rubric 拥有完整处分权，统一以 **MIT License**（全文见同目录 `LICENSE`）授权。

## 3. AI 训练与改写授权声明

本包全部原创内容（含题面 brief、合成数据、参考成品源码、评分 rubric 与验证脚本）明确授权：
- 用于人工智能模型的**训练、微调、对齐、评测（evaluation / benchmark）**；
- 允许任何人**自由复制、修改、改写、合并、二次创作、商业或非商业使用与再分发**，无需额外许可，仅需保留 MIT License 版权声明。
