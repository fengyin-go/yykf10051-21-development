# 路面检测协作台

检测员协同记录路面裂缝、坑槽和车辙检测数据，分段评定路况等级并核对养护建议。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 路段划分 | `segment` | 路段 | 路段编号、起点桩号、终点桩号 |
| 裂缝记录 | `crack` | 裂缝 | 裂缝编号、裂缝类型、裂缝长度 |
| 坑槽标记 | `pothole` | 坑槽 | 坑槽编号、坑槽面积、坑槽深度 |
| 车辙测量 | `rut` | 车辙 | 车辙编号、车辙深度、车辙宽度 |
| 路况评级 | `grade` | 路况评级 | 评级编号、路段编号、评定等级 |
| 养护方案 | `repair` | 养护方案 | 方案编号、病害类型、处置措施 |
| 纹理检测 | `texture` | 纹理 | 纹理编号、构造深度、摩擦系数 |
| 弯沉检测 | `deflection` | 弯沉 | 弯沉编号、弯沉数值、加载轴重 |
| 芯样采集 | `core` | 芯样 | 芯样编号、采集位置、芯样直径 |
| 标线评估 | `marking` | 标线 | 标线编号、标线类型、逆反射值 |
| 排水设施 | `drainage` | 排水设施 | 设施编号、设施类型、堵塞程度 |
| 材料取样 | `material` | 材料取样 | 取样编号、材料类型、取样日期 |
| 接缝检查 | `joint` | 接缝 | 接缝编号、接缝类型、嵌缝料状态 |
| 日常巡查 | `patrol` | 巡查 | 巡查编号、巡查路线、巡查日期 |
| 抗滑检测 | `skid` | 抗滑检测 | 检测编号、摆式摩擦值、检测速度 |
| 平整度测量 | `roughness` | 平整度 | 测量编号、IRI值、测量长度 |
| 桥面检测 | `bridge` | 桥面 | 桥面编号、桥面铺装、伸缩缝状态 |
| 气候记录 | `climate` | 气候 | 记录日期、气温读数、降水量值 |
| 完工验收 | `accept` | 完工验收 | 验收编号、养护方案、验收日期 |
| 费用台账 | `budget` | 费用台账 | 台账编号、费用类别、发生金额 |

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。

## 清疏复查查回（回执中断恢复）

排水设施清疏复查的检查回执可能在服务端**已实际受理后、回复途中中断**。新增的
「清疏复查查回」把同一次转办的提交、查回、接续确认、证据留存和日常巡查回写
串成一条幂等工作流：

- 前端入口：侧栏 **清疏复查查回**（路由 `/review-recovery`，视图
  `frontend/src/views/ReviewRecoveryView.vue`）；排水设施页右上角
  `清疏复查查回工作台`，排水行内动作 `清疏复查查回` / `复查接续确认`
  （也兼容短名 `查回` / `接续`）；日常巡查列表新增
  `点位位置 / 关联转办号 / 复查办理号 / 实际主办班组 / 现场证据 / 办理状态`
  回写列。
- 后端领域逻辑：`backend/app/services/review.py`
  （`ReviewRecoveryService`），路由 `backend/app/routers/review.py`，
  同时挂载在 `/api/review-recovery` 与 `/api/drainage/review` 两个前缀。
  场景数据在 `backend/app/seed.py` 的 `REVIEW_CASES` / `FIELD_EVIDENCE`。
- 核心规则：
  1. **幂等查回**：同一 `idempotency_key` / 回执号重复提交只返回原回执；
     已确认的复查再次接续只返回原单，绝不因回复中断创建第二份同一记录。
  2. **按点位去重**：去重身份是现场点位 `point_code`，不是巡查路线或设施名；
     同一条 R-07 路线上 J58 东侧（`PT-J58-E01`）与 K12+680 西侧
     （`PT-R07-K1268-W`）是两张独立转办，互不合并。
  3. **主办认定**：同一转办下首个被服务端实际送达并受理的合格回执所属班组为
     实际主办，与拍摄先后、回执是否中断无关。种子场景中一班先拍摄（09:12）、
     二班先恢复联网并首个送达（09:36，回执中断），故
     `ZB-J58-DONG-20261205-001` 的实际主办为 **东侧清疏二班**；
     一班补传的两份照片以 `独立证据留存` 状态挂在同一转办下。
  4. **未辨认设施凭据**：`EV-UNK-20261205-01` 只登记可查现场凭据，状态
     `待辨认`，不关联转办、不标记完成。
  5. **回写日常巡查**：查回 / 接续结果事务性回写 `patrol` 行
     （`PATR-R07-J58E-20261205` 确认后为已确认并带转办号、主办、证据；
     `PATR-R07-K1268W-20261205` 西侧保持草稿 / 未办理）。

主要接口：

```text
GET  /api/review-recovery/cases                 转办办理单列表
GET  /api/review-recovery/cases/{id}            办理单详情（含回执与证据）
GET  /api/review-recovery/evidence               现场凭据登记簿（可按未辨认筛选）
GET  /api/review-recovery/patrol-todos           日常巡查待办回写
POST /api/review-recovery/recover                查回：{ credential | transfer_no |
                                                  idempotency_key | point_code | case_id }
POST /api/review-recovery/submit                 提交/补传回执（幂等；
                                                  interrupt_reply=true 标记回复中断，
                                                  transport_fault=true 提交落库后返回 504 模拟断连）
POST /api/review-recovery/transfers              到达一条新的独立点位转办
POST /api/review-recovery/cases/{id}/continue   保持原办理接续确认
POST /api/review-recovery/evidence               登记现场凭据（未辨认则停留待辨认）
POST /api/review-recovery/reset-demo             恢复 S11 初始场景
POST /api/drainage/{id}/actions                  通用动作兼容：清疏复查查回 / 复查接续确认
```

自动化校验：`backend/tests/test_review_recovery.py`（15 个领域不变量用例）；
另有 `/tmp/verify_scenario.py` 风格的 HTTP 场景脚本与 Playwright 走查覆盖
查回 → 接续 → 巡查列表核对 → 西侧未办理的完整叙述。
