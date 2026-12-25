---
title: "文件版本"
sidebar: overview
---

本站介紹 OrcaPen **{{< var version >}}**。請依[散布與安裝](../distribution.md)從 [`v{{< var version >}}` 標籤](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/v{{< var version >}})安裝。若專案使用 2.0.0，請先閱讀[從 2.x 升級](#upgrading-from-2x)。

| 版本 | 安裝來源 | 文件 |
| --- | --- | --- |
| {{< var version >}}（目前版本） | 發布標籤 `v{{< var version >}}` | 本站 |
| 3.0.6 | [發布標籤 `v3.0.6`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.6) | [3.0.6 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.6/) |
| 3.0.5 | [發布標籤 `v3.0.5`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.5) | [3.0.5 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.5/) |
| 3.0.4 | [發布標籤 `v3.0.4`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.4) | [3.0.4 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.4/) |
| 3.0.3 | [發布標籤 `v3.0.3`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.3) | [3.0.3 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.3/) |
| 3.0.2 | [發布標籤 `v3.0.2`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.2) | [3.0.2 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.2/) |
| 3.0.1 | [發布標籤 `v3.0.1`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.1) | [3.0.1 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.1/) |
| 3.0.0 | [發布標籤 `v3.0.0`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v3.0.0) | [3.0.0 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v3.0.0/) |
| 2.0.0 | [發布標籤 `v2.0.0`](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/v2.0.0) | [2.0.0 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v2.0.0/) |
| 預覽版（中繼資料 1.0.0） | [公開原始碼預覽版](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/tree/947a216d295d3ceadd1dc06bcd34e8aebf61ff0c) | 未保存 |

只有最新的版本會收到修正，較早的版本保留文件供查閱。每個正式發布的版本都保留隨該版發布的文件，版本選單會列出這些版本。預覽版的套件中繼資料標示 `1.0.0`，但從未建立標籤或正式發布，其文件也沒有另存為獨立版本。

取得模擬輸入與結果請見[模擬案例與下載](../simulation/downloads.qmd)。

## 從 2.x 升級 {#upgrading-from-2x}

3.0.0 移除或更名了部分元件，拒絕 2.0.0 原本會默默繪製的輸入，改變了數個模擬元件宣告接地與連接埠的方式，也調整了選用相依套件。圖層名稱與 2.0.0 既有圖層的 GDS 編號都不變。請逐項檢查與專案相關的部分，再用 3.0.0 重新建立版圖，並與 2.0.0 的 GDS 比對後再使用。

### 更名與移除的元件

舊名稱沒有保留別名。請修改匯入、模組路徑與 `gf.get_component()` 使用的名稱。

| 2.0.0 | 3.0.0 |
| --- | --- |
| `straight` | 已移除。請改用 `gf.components.straight(length=..., cross_section="cpw_6_7_6")` 或其他 CPW 橫截面。 |
| `square_pad_capacitor` | `grounded_square_pad_qubit_coupon` |
| `circular_pad_capacitor` | `grounded_circular_pad_qubit_coupon` |
| `tsv_grounded_simple_pad` | `tsv_grounded_square_pad_qubit` |
| 模組 `orcapen_sc_pdk.cells.simulation.scgsim.simple_pad` | 模組 `orcapen_sc_pdk.cells.simulation.scgsim.grounded_pad_qubit_coupon` |

### 現在會引發錯誤的輸入

2.0.0 會默默取整或照樣繪製下列輸入；3.0.0 則引發 `ValueError` 並指出參數名稱。

- **不在格點上的長度與位置。** 元件直接繪製的長度與位置都必須是 1 nm 格點（0.001 µm）的整數倍。請先將計算出的數值取整，例如 `round(value, 3)`；錯誤訊息會列出最接近的兩個格點值。
- **小於 2 nm 的特徵。** 繪製的寬度、間隙、長度或半徑小於 0.002 µm（2 個格點）時會被拒絕；彎曲半徑小到內側邊緣無法維持這個尺寸時也一樣。
- **零、負值與非有限值。** NaN、無限大、零或負的尺寸會引發 `... must be finite and positive`。許多錯誤訊息的措辭也有變動，比對錯誤文字的程式碼需要更新。
- **沒有直線段的蜿蜒線。** `resonator_meander` 以彎曲開始並以彎曲結束時，需要 `meanders >= 2`；`resonator` 同時設定 `meander_start_with_bend` 與 `meander_end_with_bend` 時也一樣。2.0.0 只會畫出一個彎曲並忽略 `length`。
- **`launcher`。** `pad_width` 必須大於 2 µm，集總連接埠的薄片才能放進焊墊內。
- **`kosen2024_flip_chip_xmon_qubit`。** `qubit_pad_length`、`qubit_pad_width` 與 `coupling_electrode_width` 必須是偶數個格點，量子位元無法繪製的尺寸也會被拒絕。
- **Purcell 讀取元件**（`capacitive_coupling_intrinsic_individual_purcell_filter_readout_resonators`）。`readout_open_length`、`shared_short_length`、`coupled_length` 與 `filter_open_length` 的預設值已取整到格點。明確傳入 2.0.0 的預設值（例如 `readout_open_length=2539.512388`）現在會引發錯誤，請改用新的預設值。

### 相同輸入下會改變的版圖

請重新建立下列元件，並與 2.0.0 的 GDS 比對：

- `disk_flip_chip_qubit`：兩條接面引線的端帽略有改變，引線遠端改為方形。在預設值下，每層的差異約 0.002 µm²。
- `kosen2024_flip_chip_xmon_qubit`：原本會畫出 1 nm 邊的組態形狀會改變；焊墊與耦合電極子元件改為直接畫在量子位元元件內，因此 GDS 階層會改變。
- `resonator(route_to_qubit_resonator_segment=True)`：蝕刻改在佈線完成後推導，佈線金屬在接上量子位元段的位置不再被切斷。
- 半徑約 0.1 µm 以下的圓角與圓弧會用較少的點繪製，確保沒有邊短於 2 nm。
- `launcher`：`D0_TOP_SIM_BOUNDARY` 上的集總連接埠薄片比焊墊窄 2 µm，並與焊墊及接地各重疊 1 nm。這會改變 `small_airbridge_chip` 與 `cpw_meander_airbridge_lumped_coupon`。
- `manhattan_style_junction` 多了一個子元件；攤平後的形狀不變。

### 模擬元件、連接埠與接地

- **Net 連接埠。** 宣告元件語意的元件，會為每個 Net 加上一個名為 `net:<id>`、類型為 `net_label` 的連接埠。這些連接埠用來標示導體，不是模擬連接埠。複製或計算子元件的所有連接埠時，請略過它們：

  ```python
  from orcapen_sc_pdk.ports import NON_SIMULATION_PORT_TYPES

  c.add_ports([p for p in ref.ports if p.port_type not in NON_SIMULATION_PORT_TYPES])
  ```

- **接地來自 PDK 配方。** `finite_ground_cpw_coupon` 與 `cpw_airbridge_coupon` 改為宣告單一的 `GROUND`，取代 `GROUND_PLUS` 與 `GROUND_MINUS`；`flip_chip_pad_coupon` 以 `GROUND` 取代 `UPPER_GROUND`。SCGSim 會從接地遮罩推導接地，因此這些元件與接地焊墊量子位元測試元件不再於 M1 繪圖層畫出接地多邊形。請將 Net 綁定到 `GROUND`。
- **`small_airbridge_chip`。** 新增集總連接埠 `o_lumped_left` 與 `o_lumped_right`，並將空橋依序命名為 `AIRBRIDGE_0`、`AIRBRIDGE_1` 等，列於 `info["airbridge_instance_names"]`。
- **模擬取樣下的樣條帶。** 以 `curve_sampling="simulation"` 建立時只繪製多邊形，元件語意中不再宣告 `boundary_curves`。

### 環境與筆記本

- 選用的 `circuit-runtime` extra 已移除，請從安裝命令中刪去 `[circuit-runtime]`。在原始碼檢出中，電路筆記本改用 `uv sync --group circuit-notebooks` 安裝的 SCNSim。
- 原始碼檢出的筆記本群組改釘選較新的 SCGSim 3.0.0rc6 修訂版。請以原本使用的群組重新執行 `uv sync`。這版 SCGSim 會把接面與集總連接埠薄片的邊緣當作表面帶的起點，因此其表面帶數值無法與 2.0.0 釘選版本的結果直接比較。
- `notebooks/SCGSimExamples/` 下的教學資料夾 `SimplePad` 與 `CircularPad` 已改為 `GroundedSquarePadQubit` 與 `GroundedCircularPadQubit`。環境變數也同樣更名：`SIMPLEPAD_*` 與 `SIMPLE_PAD_*` 改為 `GROUNDED_SQUARE_PAD_QUBIT_*`，`CIRCULAR_PAD_*` 改為 `GROUNDED_CIRCULAR_PAD_QUBIT_*`。

### 文件連結

模擬區已重新編排。2.0.0 的 `straight` 元件頁面，以及關於模擬筆記本、已記錄案例、Driven Modal、集總 RLC 本徵模態與 Q3D ACRL 需求和六個模擬工具主題的頁面，在原網址都已沒有對應頁面。[2.0.0 版文件](https://ncuphy-ltlab.github.io/orcapen-sc-pdk/v2.0.0/)仍保留這些內容。

## 從 1.x 升級 {#upgrading-from-1x}

2.0.0 變更了每個晶粒與表面圖層的 GDS 圖層編號（layer 與 datatype）。圖層名稱不變，`DICE`、`TEXT` 等全域圖層的編號也不變。

- 以圖層名稱繪圖的元件（例如 `L.D0_TOP_M1_DRAW`）不需修改，用 2.0.0 重新建立即可。
- 寫死圖層編號的程式碼（例如以 `(1, 0)` 表示 `D0_TOP_M1_DRAW`）必須改用圖層名稱或 2.0.0 的編號，此例為 `(2051, 0)`。
- 以 1.x 寫出的 GDS 檔，請用 `orcapen_sc_pdk.tech` 的 `remap_legacy_layers(gf.import_gds(path))` 轉換。

完整範例與新舊編號對照表請見[從 OrcaPen 1.x 遷移版圖](../start/layers.qmd#migrate-a-layout-from-orcapen-1x)。

## 模擬資料快照（Data Snapshot）

模擬資料採用獨立的 `data-YYYY.MM.DD-rN` 版號。[data-2026.11.01-r1 資料快照](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk/releases/tag/data-2026.11.01-r1)僅含四個 Grounded Square Pad Qubit 案例，各次執行保留原本的 PDK、SCGSim 與求解器（Solver）版本。
