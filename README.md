# ClawHunt #10980 · 广告投放·Visual Coding 数据看板（困难 · 客户场景 #02162）交付题包

**产品名称**：AdPulse 跨渠道广告投放归因与预算沙盘驾驶舱
**题包构成**：完整 B1 Visual Coding 评测题包（四部分同目录齐全），零外部 CDN / 零 npm 依赖，支持离线本地 HTTP 服务运行。

---

## 一、四部分目录与验收 5 条对照

| 目录 / 文件 | 内容说明 |
| --- | --- |
| `01_task_and_materials/` | **第 1 部分：原始需求与输入素材** —— `brief.md`（真实委托三轮需求演进：归因模型、预算沙盘、疲劳预警与合规终审）、`DATA_DICTIONARY.md`、`reference_wireframe.svg` 参考布局线框图、`inputs/` 全部合成 JSON 数据（6 渠道、12 计划、36 素材、1008 条分小时指标、180 条分日指标、1800 条多触点旅程）与可复现生成脚本 `generate_seed.py`（固定种子 `202612162`） |
| `02_reference_solution/` | **第 3 部分：参考成品** —— 可直接运行的完整原生 HTML5/CSS/JS/SVG 代码（`index.html`、`styles.css`、`js/attribution.js` 核心归因引擎、`js/app.js` 交互控制、`data/` 离线数据）与构建/启动说明 `README.md` |
| `03_acceptance_rubric/` | **第 4 部分：验收 Rubric** —— `rubric.json`（**32 条严格「是/否」布尔判据**，覆盖视觉 V01–V08、交互功能 F01–F16、定量结果 Q01–Q08）与自动评分脚本 `score_rubric.py`（Playwright Chromium 真实交互 + 独立 Python 定量参考实现交叉比对） |
| `04_source_and_license/` | **素材来源与授权说明** —— `PROVENANCE_AND_LICENSE.md`（MIT License、100% 原创代码与 SVG、合成数据无隐私/无真实凭证、明确覆盖 AI 模型训练与评测并允许改写加工）、`LICENSE`、`RUBRIC_DESIGN.md` |
| `scenario_identity.json` & `verify_uniqueness.py` | **单题专属身份标识与唯一性校验**（对应验收第 5 条：本单唯一场景 `#02162`、专属产品名 `AdPulse`、专属主题色与布局特征、专属领域计算规则与种子） |
| `evidence/` | **真实干净环境实测证据**：6 张 1280×800 PNG 截图（本单全新生成，非旧模板复制）+ `clean_verify.log`（32 项全 True、0 控制台错误、0 页面异常）+ `rubric_results.json` |

### 验收标准 5 条逐条回应

1. **四部分齐全放同一仓库**：见上方 `01_` ~ `04_` 四个一级目录。
2. **参考成品在干净环境启动运行并达可交付水准**：纯原生零依赖，任意静态 HTTP server 即可启动；实现末次点击/线性/时间衰减(7d 半衰)/Markov 移除效应四模型、预算守恒幂函数边际递减沙盘、7×24 热力图、日度趋势十字线、36 素材疲劳雷达、多触点旅程抽屉、CSV 导出与合规声明，与 `brief.md` 逐条对应。
3. **Rubric 对视觉、功能、定量结果各有可判定（是/否）达标条件**：32 条全部布尔可判定，其中定量项由 `score_rubric.py` 内置的独立纯 Python 参考实现（直接从原始 JSON 计算）与页面实际计算数值交叉验证（误差 < 1e-6）。
4. **附素材来源与授权说明**：见 `04_source_and_license/PROVENANCE_AND_LICENSE.md` 与 `LICENSE`，授权覆盖训练与评测并允许改写。
5. **属指定场景与题型，不与其他单重复**：`scenario_identity.json` 记录唯一场景 `#02162` 与本作品专属产品名/主题色/布局特征，`verify_uniqueness.py` 自动校验通过（13/13 PASS）。

---

## 二、快速运行与验证命令

### 1. 启动参考成品（无需联网、无需 npm install）
```bash
cd 02_reference_solution
python -m http.server 8765
# 浏览器打开 http://127.0.0.1:8765/
```
（也可直接双击 `02_reference_solution/index.html` 打开，内嵌 `data/bundle.js` 已支持 file:// 协议离线运行。）

### 2. 一键运行 32 项自动 Rubric 评分（需 Python + Playwright Chromium）
在仓库根目录执行：
```bash
python -X utf8 03_acceptance_rubric/score_rubric.py --capture --log evidence/clean_verify.log
```
脚本会在随机空闲本地端口启动 HTTP server，以 1280×800 视口启动 Chromium 执行真实鼠标点击、滑块拖动、键盘 Esc 关闭抽屉、hover 热力图与趋势图、CSV 导出，以及独立 Python 定量核对，打印每条 `True/False` 并返回退出码 0。

### 3. 场景唯一性与素材合规自检
```bash
python -X utf8 verify_uniqueness.py
python -X utf8 01_task_and_materials/generate_seed.py  # 可 100% 复现 inputs/ 数据
```

---

## 三、本单实测结论摘要（详见 `evidence/clean_verify.log`）

- Rubric 布尔判据：**32 / 32 True**（视觉 8/8、功能 16/16、定量 8/8）
- 控制台 `console.error`：**0** 条；未捕获 `pageerror`：**0** 条
- 时间衰减/线性/末次点击/Markov 归因收入与独立 Python 实现最大相对误差：`0 ~ 5.6e-16`
- 预算沙盘总预算守恒误差：`0.00e+00`，边际响应严格符合 `r^γ` 幂函数

## 四、证据截图清单（均为本次 1280×800 真实 Playwright 截取）

- `evidence/01_overview_7d_lastclick.png`：近 7 天末次点击默认全景首屏
- `evidence/02_markov_model_insight.png`：14 天 Markov 模型切换与模型漂移洞察
- `evidence/03_budget_simulator_adjusted.png`：预算沙盘多滑块非对称调整（千川 +30%、百度 -40%、Meta +20%）与预测增量
- `evidence/04_journey_drawer.png`：点击小红书渠道行打开的多触点旅程抽屉（6 条样本及各触点权重/分摊金额）
- `evidence/05_heatmap_trend_fatigue.png`：转化率热力图、日度趋势图与高疲劳素材筛选视图
- `evidence/06_rubric_score_report.png`：自动生成的 32 项 Rubric 评分报告（全部 PASS ✓）

授权：MIT License（见 `04_source_and_license/LICENSE`），覆盖 AI 模型训练、评测与改写加工。
