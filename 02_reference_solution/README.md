# AdPulse 参考成品 · 构建与运行说明

AdPulse 是一个**零外部依赖、纯原生 HTML5 + CSS + ES Module/JS + SVG** 实现的跨渠道广告投放归因与预算沙盘看板。无任何外部 CDN、无 npm 包依赖，断网与 `--offline` 环境下均可直接运行。

## 一键启动

```bash
cd 02_reference_solution
python -m http.server 8765
# 浏览器访问 http://127.0.0.1:8765/
```

由于内嵌了离线数据包 `data/bundle.js`（由 `01_task_and_materials/inputs/*.json` 原样打包生成，内容完全一致），直接双击 `index.html` 用 `file://` 协议打开也可完整运行。

## 文件结构

- `index.html`：页面骨架（顶栏、KPI 卡、归因对比、预算沙盘、归因明细表、热力图、趋势图、素材疲劳、旅程抽屉、合规页脚）
- `styles.css`：深色霓虹青视觉体系、响应式网格、抽屉与滑块样式
- `js/attribution.js`：归因与预算沙盘核心纯函数引擎（CommonJS/浏览器双兼容，可被 Node 验证脚本直接 require）
- `js/app.js`：状态管理、SVG 渲染、交互绑定（时间/渠道筛选、4 模型切换、滑块模拟、热力图 hover、趋势十字线、素材筛选、旅程抽屉、CSV 导出）
- `data/*.json`：与 `01_task_and_materials/inputs/` 完全一致的原始输入数据副本
- `data/bundle.js`：离线数据包（window.ADPULSE_DATA）

## 构建说明

无需编译或打包。若需从 `inputs/` 重新生成 `bundle.js`：

```bash
python tools/build_data_bundle.py
```
