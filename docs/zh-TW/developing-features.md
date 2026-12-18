---
title: "開始貢獻"
sidebar: development
page-navigation: true
---

透過[公開儲存庫](https://github.com/NCUPHY-LTLab/orcapen-sc-pdk)貢獻可重複利用的 cell、製程紀錄、範例或文件。本頁說明如何建立工作目錄，以及一項變更如何從 Issue 走到合併的 PR。若要撰寫 cell，請接著閱讀[什麼是 cell](contributing/what-is-a-cell.md)與[建構規則](contributing/rules.md)。

## 建立開發工作目錄

```bash
git clone https://github.com/NCUPHY-LTLab/orcapen-sc-pdk.git
cd orcapen-sc-pdk
uv sync -p 3.12
```

這會安裝 PDK 與開發工具 pytest、Ruff。請執行 `uv run python --version` 確認 Python 版本。若要設定檢視工具，請參閱[預覽元件](start/preview-cells.qmd)。文件相依套件與預覽方式請見[文件與網站](docs-publishing.md)。

若 GDSFactory+ 擴充套件在 `pyproject.toml` 或 `uv.lock` 加入本機環境設定，請將這些變更保留在本機工作目錄。

## 一項變更的流程

1. **Issue。** 說明目標，以及怎樣才算完成。較大的工作、新的 cell 或公開介面的變更從這裡開始；小而明確的修正可以直接開 PR。
2. **Issue 分支。** 在為該 Issue 建立、從 `develop` 分出的分支上工作。
3. **PR 併入 `develop`。** 寫明對應的 Issue、變更內容，並為每個驗收項目附上證據（見[提交變更](#submit-a-change)）。標上一個影響 label：`breaking`、`enhancement`、`bug` 或 `documentation`，它決定下一版的版號（見[發布流程](releasing.md#labels)）。
4. **審查。** 審查者依 Issue 檢查變更；若是 cell，也依[建構規則](contributing/rules.md)檢查。CI 與審查通過後，由本儲存庫的 Architecture Lead 合併。

## 預覽並檢查 cell {#preview-a-component}

使用方式與檢視工具設定請見[預覽元件](start/preview-cells.qmd)。每個 cell 模組都以這個區塊結尾（[H5](contributing/what-is-a-cell.md#h5)）。執行檔案時會先啟用 PDK，再顯示它的主要 cell；打開開關時，還會檢查 SCGSim 能否為它建模並產生網格。cell 要在 `activate()` 之後才建，因為 cell 會在啟用中的 PDK 裡依名稱查找其他 cell 與 cross-section。

```python
if __name__ == "__main__":
    # Imported here so importing a cell module loads neither the preview nor the check.
    from orcapen_sc_pdk.checks import check_simulation_drc
    from orcapen_sc_pdk.pdk import activate
    from orcapen_sc_pdk.preview import show

    RUN_SIMULATION_DRC = False

    activate()
    component = my_cell()
    show(component)
    if RUN_SIMULATION_DRC:
        check_simulation_drc(component)
```

- **開關。** `RUN_SIMULATION_DRC` 在儲存庫裡保持 `False`；要執行檢查時，在自己的工作目錄裡改成 `True`。檢查需要 SCGSim，它在 `palace-notebooks` 相依套件群組裡：`uv sync --group palace-notebooks`。
- **檢查做什麼。** `check_simulation_drc` 依 Palace 筆記本的方式把元件交給 SCGSim：使用能容納它所宣告各層級的最小 PDK 堆疊，並帶上 PDK 的材料、文獻中央值的 Surface-EPR 薄膜和一個真空包覆區。它對 Palace 的 Eigenmode 與 Electrostatic 模擬執行 SCGSim 的 `simulation_drc`，並印出每份報告。任一階段拒絕時，它會拋出 SCGSim 的錯誤，說明版圖哪裡有問題、該怎麼修。
- **Net。** 檢查會綁定傳入的 Net，例如 `check_simulation_drc(component, nets={"signal": ("SIGNAL",), "ground": ("GROUND",)})`。沒有傳入時，它綁定導體區域宣告的 `metadata.physical_net`：寫了同一個 Net 的區域共用該 Net，沒寫的區域各自是一個 Net。cell 完全沒有宣告時，所有導體都在同一個 Net，所以檢查找得出讓幾何無法建模或產生網格的問題，但找不出本該分開卻碰在一起的兩塊導體。每份印出的報告都會說明用了哪一種綁定。
- **曲線。** 含曲線的 cell 在 `curve_sampling="simulation"` 下檢查；製作用的預設取樣不必通過（[H5](contributing/what-is-a-cell.md#h5)）。
- **只做版圖的 cell。** 沒有 `component_semantics` 的 cell 會被拒絕，並說明原因，所以它的區塊只顯示 cell。

## 先畫幾何，再寫標註 {#annotate-conductors}

cell 分成兩段來寫：先畫幾何，最後用一段標註區塊描述它。標註區塊先設定 `c.info["component_semantics"]`，這份紀錄為每塊導體命名，並給出選取它的點；接著呼叫 `add_net_ports(c)`。讀程式的人因此能分清楚 cell 畫了什麼，以及關於這些圖形的說明。每筆導體項目都用 `conductor_region` 寫，項目的格式就只寫在一個地方。

```python
import gdsfactory as gf

from orcapen_sc_pdk.helpers.layout.component_semantics import conductor_region
from orcapen_sc_pdk.ports import add_net_ports
from orcapen_sc_pdk.tech import LAYER


@gf.cell
def pad(size: float = 100.0) -> gf.Component:
    c = gf.Component()
    c << gf.components.rectangle(size=(size, size), centered=True, layer=LAYER.D0_TOP_M1_DRAW)

    c.info["component_semantics"] = {
        "schema_version": 2,
        "conductor_regions": [
            conductor_region("PAD", "D0_TOP_M1", LAYER.D0_TOP_M1_DRAW, (0.0, 0.0)),
        ],
    }
    add_net_ports(c)
    return c
```

請在 cell 函式內呼叫 `add_net_ports`：函式回傳後，`@gf.cell` 會鎖定元件。

### Net 連接埠 {#net-ports}

Net 連接埠標出它下方導體所屬的 Net。在 KLayout 按 **Show Ports**，就能看到每塊導體屬於哪個 Net，位置正是 SCGSim 選取該導體的點。`add_net_ports` 由 `component_semantics` 產生這些連接埠，所以這份紀錄仍是唯一的來源。

| 選取點 | 連接埠名稱 | 圖層 |
| --- | --- | --- |
| `conductor_regions[*].geometry.selector_point_um` | `net:<semantic_id>` | 該區域的 `gds_layer` |
| `conductor_regions[*].geometry.include_selector_points_um` 的每個點 | `net:<semantic_id>` | 該區域的 `geometry.include_layer` |
| `ground_plane_contributions[*].selector_point_um` | `net:<plane_id>` | 該筆貢獻的 `layer` |

- 每個連接埠的型別為 `net_label`，寬 1 µm，方向 0°，位於選取點捨入到 1 nm 資料庫格點後的位置。沒有選取點的紀錄不放連接埠。
- 同一個 cell 裡重複的名稱，依宣告順序加上 `#2`、`#3`……，例如 `net:D1_BOTTOM_GROUND_PLANE#2`。
- 每個 cell 只顯示自己的 Net。上層重複使用子元件時，不複製子元件的 Net 連接埠；上層在自己的 `component_semantics` 裡為各個複本命名（例如 `Q1_Disk`、`Q2_Disk`），再對自己呼叫 `add_net_ports`。
- `NON_SIMULATION_PORT_TYPES` 列出只做標註的連接埠型別，其中包含 `net_label`。複製子元件連接埠，或逐一讀取 cell 所有連接埠的程式，要略過這些型別：

```python
from orcapen_sc_pdk.ports import NON_SIMULATION_PORT_TYPES

parent.add_ports(
    port for port in child_ref.ports if port.port_type not in NON_SIMULATION_PORT_TYPES
)
```

## 讓變更聚焦

- 在 OrcaPen 放置可重複利用的佈局與製程定義。
- 使用 GDSFactory 組合元件與佈線。
- cell 一律直接以 `@gf.cell` 裝飾，GDSFactory+ 只辨識這種寫法。含曲線的 cell 接收 `curve_sampling: CurveSampling = FABRICATION`，並傳給巢狀 cell 與曲線 helper；詳見[曲線取樣](usage/curve-sampling.md)。
- 每個 cell 模組都用同樣的結構：先寫幾何，再寫[標註區塊](#annotate-conductors)，最後是 [`__main__` 區塊](#preview-a-component)（[H5](contributing/what-is-a-cell.md#h5)）。
- 優先使用既有的共用 helper。新的 helper 函式，不論私有或共用，都要列在 Issue 上並說明為何沒有既有函式適用，由儲存庫擁有者核准（[H2](contributing/what-is-a-cell.md#h2)）。
- 使用 SCGSim 準備模擬、整合求解器並分析回傳結果。
- 將私人佈局、參數與執行目錄保留在使用端專案。

新增介面前，先檢查相關既有原始碼與範例。將相關文件放在描述其公開行為的位置。

## 提交變更 {#submit-a-change}

在 PR 中說明變更的行為、受影響的公開介面及已執行的檢查。已儲存的科學結果應與原始模型及執行環境對應；修改教學不會重新執行結果。

套件角色請見[工作區與相關套件](home/ecosystem-workspace.md)；來源與執行期的界線請見[SCGSim 整合](features/scgsim-integration.md)；筆記本配對與部署請見[文件與網站](docs-publishing.md)。

### 候選 cell

候選 cell 是尚未成為 Library 一部分的新 cell；Library 是本儲存庫 `develop` 分支所帶的已註冊 cell 集合。合併進 `develop` 的內容都會隨下一版發布，使用者從該版的標籤安裝，GDSFactory+ 也會列出 `develop` 中的 cell，所以 `develop` 不放候選 cell：放在那裡的候選 cell 會變成別人可以依賴的東西。

候選 cell 放在它的 Issue 分支上，也就是為提出它的 Issue 所建立的分支。repository 擁有者可以把它合併到個人分支來試用；個人分支是擁有者自己用來預覽工作的分支。這裡的個人分支是公開的，所以含有私人設計的候選 cell 要改從私人佈局儲存庫開始。
