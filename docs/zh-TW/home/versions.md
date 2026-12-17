---
title: "文件版本"
sidebar: overview
---

本站介紹 OrcaPen **2.0.0**，這是第一個正式發布的版本。請依[散布與安裝](../distribution.md)從 [`v2.0.0` 標籤](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v2.0.0)安裝。

| 版本 | 安裝來源 | 文件 |
| --- | --- | --- |
| 2.0.0（目前版本） | 發布標籤 `v2.0.0` | 本站 |
| 預覽版（中繼資料 1.0.0） | [公開原始碼預覽版](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/947a216d295d3ceadd1dc06bcd34e8aebf61ff0c) | 未保存 |

預覽版的套件中繼資料標示 `1.0.0`，但從未建立標籤或正式發布，其文件也沒有另存為獨立版本。版本選單只列出正式發布的版本。

取得模擬輸入與結果請見[模擬案例與下載](../simulation/downloads.qmd)。

## 從 1.x 升級 {#upgrading-from-1x}

2.0.0 變更了每個晶粒與表面圖層的 GDS 圖層編號（layer 與 datatype）。圖層名稱不變，`DICE`、`TEXT` 等全域圖層的編號也不變。

- 以圖層名稱繪圖的元件（例如 `L.D0_TOP_M1_DRAW`）不需修改，用 2.0.0 重新建立即可。
- 寫死圖層編號的程式碼（例如以 `(1, 0)` 表示 `D0_TOP_M1_DRAW`）必須改用圖層名稱或 2.0.0 的編號，此例為 `(2051, 0)`。
- 以 1.x 寫出的 GDS 檔，請用 `orcapen_sc_pdk.tech` 的 `remap_legacy_layers(gf.import_gds(path))` 轉換。

完整範例與新舊編號對照表請見[從 OrcaPen 1.x 遷移版圖](../start/layers.qmd#migrate-a-layout-from-orcapen-1x)。

## 模擬資料快照（Data Snapshot）

模擬資料採用獨立的 `data-YYYY.MM.DD-rN` 版號。[data-2026.11.01-r1 資料快照](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/data-2026.11.01-r1)僅含四個 Grounded Square Pad Qubit 案例，各次執行保留原本的 PDK、SCGSim 與求解器（Solver）版本。
